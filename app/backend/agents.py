"""
Managed-agents style pipeline: an Orchestrator plans the run (which
specialist agents to invoke, and whether to delegate to the Data Ingestion
Agent first), then the chosen specialists run in sequence, each building on
the last, culminating in a grounded recommendation. Fixed-order execution
alone reads as a debate structure, not orchestration -- the Orchestrator is
what makes the agent list and step order an actual runtime decision instead
of a hardcoded constant.
"""

import json
import os

from ingestion_agent import count_unsynced_files, run_ingestion_agent
from llm_provider import LLMProvider
from scout_agent import run_scout_agent
from profile_agent import resolve_profile
from store import get_persona_context


def _format_decisions(decisions) -> str:
    if not decisions:
        return (
            "(none yet -- this is a brand new profile with no decisions recorded. "
            "Say so plainly rather than inventing grounding that doesn't exist.)"
        )
    blocks = []
    for d in decisions:
        blocks.append(
            f"[{d['id']}] ({d['year']}) SITUATION: {d['situation']}\n"
            f"  CHOICE: {d['choice']}\n"
            f"  REASONING AT THE TIME: {d['reasoning_at_time']}\n"
            f"  OUTCOME: {d['outcome']} (satisfaction: {d['satisfaction']})\n"
            f"  REFLECTION: {d['reflection']}"
        )
    return "\n\n".join(blocks)


PIPELINE = [
    {"name": "pattern", "label": "Pattern Agent"},
    {"name": "goal_alignment", "label": "Goal Alignment Agent"},
    {"name": "devils_advocate", "label": "Devil's Advocate Agent"},
    {"name": "synthesis", "label": "Synthesis Agent"},
]
AGENT_LABELS = {s["name"]: s["label"] for s in PIPELINE}

# Shared identity every agent operates under -- including the Orchestrator.
# Without this, the system optimizes for "answer the question well," which
# drifts toward generic helpfulness. The actual objective is narrower and
# more specific: this person's stated long-term goals, not questions in
# general.
MISSION_STATEMENT = (
    "Chronicle's mission with this person is singular: increase the probability that they "
    "achieve their own stated long-term goals, listed below. Every agent serves that mission "
    "directly, not the question in the abstract -- weigh options by what actually moves this "
    "specific person toward those specific goals, not by generic good-advice conventions. "
    "Being right in general is not the job; being right for this person's stated goals is."
)

ORCHESTRATOR_INSTRUCTION = (
    "You are the Orchestrator Agent inside Chronicle. " + MISSION_STATEMENT + " Before any "
    "specialist agent runs, you decide the execution plan for this request -- you do not do "
    "any reasoning about the dilemma yourself.\n\n"
    "You are given the person's stated goals, the current dilemma, how many decisions are "
    "currently in their grounding history, and how many unsynced documents are waiting in "
    "their connected Google Drive.\n\n"
    "Decide:\n"
    "1. sync_drive_first (bool) -- true if there are unsynced Drive documents that should be "
    "pulled in before reasoning, so the recommendation is grounded in the most complete "
    "picture available. False if there's nothing unsynced, or Drive isn't connected.\n"
    "2. dispatch_scout (bool) -- true whenever the dilemma names a specific external company, "
    "role, program, place, or opportunity. Real-world context (typical comp/equity, risk profile, "
    "role scope, stage-specific norms, or whatever's relevant to what's named) is almost always "
    "additive on top of the person's own history, which can only tell you about them, not about "
    "the external thing they're evaluating -- so default to true whenever something external and "
    "specific is named, not just when it feels necessary. False only for purely internal/personal "
    "dilemmas with no named external party.\n"
    "3. dispatch_quant (bool) -- true only if the dilemma turns on concrete numbers that need "
    "actual computation or comparison to reason about well: money, equity, salary figures, "
    "percentages, timeframes, probabilities/rates. Most career and life dilemmas are genuinely "
    "qualitative -- role fit, values, ownership, comfort with risk -- and have no real numbers to "
    "crunch, so default to false. Only set true when there's real arithmetic or quantitative "
    "comparison to be done, not just because a number is mentioned in passing.\n"
    "4. reasoning_agents (list) -- the ordered list of specialist agents to run this request, "
    "chosen from: pattern, goal_alignment, devils_advocate, synthesis. Weigh this against how "
    "central the dilemma is to the person's stated goals: a dilemma that bears directly on "
    "one of those goals needs the full four-agent analysis, since each depends on the "
    "previous one's output. Only drop devils_advocate if the dilemma is trivial or has no "
    "real tradeoff against those goals.\n"
    "5. plan_note (string) -- one sentence explaining the plan, written for a person watching, "
    "not a log line.\n\n"
    'Return JSON: {"sync_drive_first": bool, "dispatch_scout": bool, "dispatch_quant": bool, '
    '"reasoning_agents": [...], "plan_note": "..."}'
)


def plan_pipeline(query: str, persona, decisions_count: int, unsynced_drive_files: int) -> dict:
    from google import genai

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    goals = persona.get("stated_goals") or []
    goals_block = "\n".join(f"- {g}" for g in goals) if goals else "(not stated yet)"
    prompt = (
        f"PERSON'S STATED GOALS:\n{goals_block}\n\n"
        f"CURRENT DILEMMA: {query}\n"
        f"Decisions currently in grounding history: {decisions_count}\n"
        f"Unsynced documents waiting in connected Drive: {unsynced_drive_files}\n"
    )
    response = client.models.generate_content(
        model="gemini-3.5-flash",
        contents=prompt,
        config={
            "system_instruction": ORCHESTRATOR_INSTRUCTION,
            "response_mime_type": "application/json",
            # this is a structured classification decision, not creative
            # writing -- unlike the reasoning agents (which deliberately use
            # temperature 1.0 for varied phrasing), the plan should be as
            # consistent as possible for the same dilemma across runs
            "temperature": 0.1,
        },
    )
    try:
        plan = json.loads(response.text)
    except json.JSONDecodeError:
        plan = {}

    plan.setdefault("sync_drive_first", unsynced_drive_files > 0)
    plan.setdefault("dispatch_scout", False)
    plan.setdefault("dispatch_quant", False)
    plan.setdefault("reasoning_agents", [s["name"] for s in PIPELINE])
    plan.setdefault("plan_note", "Running the standard four-agent analysis.")
    # never trust an agent name the model might hallucinate
    plan["reasoning_agents"] = [n for n in plan["reasoning_agents"] if n in AGENT_LABELS]
    if not plan["reasoning_agents"]:
        plan["reasoning_agents"] = [s["name"] for s in PIPELINE]
    if "synthesis" not in plan["reasoning_agents"]:  # always need a final recommendation
        plan["reasoning_agents"].append("synthesis")
    return plan

CONCISENESS_RULE = (
    "Chronicle talks like a trusted advisor who knows this person well, not like a report -- "
    "a few sharp, specific sentences beat an exhaustive one every time, and length is not a "
    "proxy for rigor. Respond in under 60 words: plain prose, 2-3 sentences, no headers, no "
    "markdown formatting, no bullet lists, no bold text. Cite decisions inline as part of a "
    "sentence using the exact bracketed ID shown for each one in the decision history below "
    "(e.g. [journal_2022], [staff_offer_decline_2022]) -- never invent an ID, and never cite "
    "as a separate 'Evidence:' line."
)

# Not part of the reasoning_agents chain -- runs standalone before it, same
# as the Scout Agent, and only when the Orchestrator's dispatch_quant flag is
# true. Most dilemmas are qualitative and never trigger this; the point is
# that the Orchestrator is making a real, visible judgment call about it
# every time, not always firing every agent.
QUANT_SYSTEM_PROMPT = (
    "You are the Quant Agent inside Chronicle. " + MISSION_STATEMENT
    + " Your job is narrow: when a dilemma turns on concrete numbers -- money, equity, "
    "salary figures, percentages, timeframes, probabilities -- actually compute and compare "
    "them, rather than leaving the reasoning agents to eyeball figures qualitatively. State "
    "the specific numbers and the comparison that matters (e.g. total effective comp over N "
    "years, breakeven point, expected value). If a number needed for the comparison isn't "
    "given, state a reasonable assumption explicitly rather than inventing false precision. "
    "3-4 sentences, plain prose, no headers, no bullet lists, no bold text."
)

SYSTEM_PROMPTS = {
    "pattern": (
        "You are the Pattern Agent inside Chronicle, a decision-support system. " + MISSION_STATEMENT
        + " Mine the given decision history for the single most relevant recurring behavioral "
        "pattern for the current dilemma. Cite specific decision IDs as evidence. "
        + CONCISENESS_RULE
    ),
    "goal_alignment": (
        "You are the Goal Alignment Agent inside Chronicle. " + MISSION_STATEMENT
        + " Given the person's stated long-term goals and their decision history, state which "
        "option in the current dilemma actually moves them toward those goals, and why. Cite "
        "specific decision IDs. " + CONCISENESS_RULE
    ),
    "devils_advocate": (
        "You are the Devil's Advocate Agent inside Chronicle. " + MISSION_STATEMENT
        + " Your job is to challenge the emerging consensus from the other agents with the "
        "single sharpest counter-argument or blind spot from the decision history -- "
        "specifically, ways the emerging answer might serve comfort or generic good-advice "
        "instinct rather than this person's actual stated goals. Be direct and specific, cite "
        "decision IDs. " + CONCISENESS_RULE
    ),
    "synthesis": (
        "You are the Synthesis Agent inside Chronicle. " + MISSION_STATEMENT
        + " You receive the outputs of the Pattern, Goal Alignment, and Devil's Advocate "
        "agents. Produce a single grounded recommendation for the person's current dilemma, "
        "explicitly citing which past decisions it's grounded in and which stated goal it "
        "serves. Do not give generic advice -- every claim must trace back to their own "
        "history and their own goals. Chronicle talks like a trusted advisor, not a report: "
        "respond in under 120 words, one short decisive paragraph, no headers, no markdown "
        "formatting, no bullet lists, no bold text. Cite decisions inline using their exact "
        "bracketed ID from the decision history (e.g. [journal_2022]), never invent an ID."
    ),
}


def build_user_prompt(
    step_name: str, query: str, persona, decisions, prior_outputs: dict,
    external_context: str = "", quant_context: str = "",
) -> str:
    identity_bits = [persona["name"]]
    identity_bits += [b for b in (persona.get("current_role"), persona.get("location")) if b]
    demo_bits = [b for b in (str(persona.get("age") or ""), persona.get("gender")) if b]

    goals = persona.get("stated_goals") or []
    goals_block = "\n".join(f"- {g}" for g in goals) if goals else "(not stated yet)"

    header = (
        f"PERSON: {', '.join(identity_bits)}" + (f" ({', '.join(demo_bits)})" if demo_bits else "")
        + "\n"
        f"This person calls you '{persona.get('agent_name') or 'Chronicle'}'.\n"
        f"STATED GOALS:\n{goals_block}\n\n"
        f"DECISION HISTORY:\n{_format_decisions(decisions)}\n\n"
        + (f"EXTERNAL CONTEXT (researched by the Scout Agent): {external_context}\n\n" if external_context else "")
        + (f"QUANTITATIVE ANALYSIS (from the Quant Agent): {quant_context}\n\n" if quant_context else "")
        + f"CURRENT DILEMMA: {query}\n\n"
    )

    if step_name == "synthesis":
        prior = "\n\n".join(
            f"--- {SYSTEM_PROMPTS[k].split('.')[0]} output ---\n{v}"
            for k, v in prior_outputs.items()
        )
        return header + f"AGENT OUTPUTS SO FAR:\n{prior}\n\nProduce the final recommendation."

    if step_name == "devils_advocate":
        prior = "\n\n".join(
            f"--- {k} output ---\n{v}" for k, v in prior_outputs.items()
        )
        return header + f"AGENT OUTPUTS SO FAR:\n{prior}\n\nChallenge this."

    return header


def run_pipeline(provider: LLMProvider, phone_number: str, query: str):
    """
    Generator that yields (step_dict) as each agent finishes, so the caller
    (FastAPI SSE endpoint) can stream progress to the frontend in real time
    instead of waiting for the whole pipeline to complete.

    Identity resolution (Profile Agent) happens first and unconditionally --
    the Orchestrator itself needs a resolved persona to plan against, so this
    isn't a delegation choice, it's a prerequisite. The Orchestrator then
    decides the actual plan -- which specialist agents run and in what
    order, and whether the Data Ingestion Agent should be delegated to first
    to pull in fresh Drive documents -- rather than the pipeline being a
    hardcoded constant.
    """
    ctx = resolve_profile(phone_number)
    persona, decisions = ctx["persona"], ctx["decisions"]

    unsynced = count_unsynced_files(phone_number)
    plan = plan_pipeline(query, persona, len(decisions), unsynced)
    yield {"agent": "orchestrator", "label": "Orchestrator Agent", "output": plan["plan_note"]}

    if plan["sync_drive_first"]:
        result = run_ingestion_agent(phone_number)
        added = result.get("added", [])
        summary = (
            f"Pulled {len(added)} new decision(s) from Drive before reasoning: "
            + ", ".join(d["id"] for d in added)
            if added
            else "Checked connected Drive -- nothing new to add."
        )
        yield {"agent": "ingestion", "label": "Data Ingestion Agent", "output": summary}
        ctx = get_persona_context(phone_number)  # refresh: ingestion may have grown the history
        persona, decisions = ctx["persona"], ctx["decisions"]

    external_context = ""
    if plan["dispatch_scout"]:
        external_context = run_scout_agent(query)
        yield {"agent": "scout", "label": "Scout Agent", "output": external_context}

    quant_context = ""
    if plan["dispatch_quant"]:
        quant_prompt = build_user_prompt("quant", query, persona, decisions, {}, external_context)
        quant_result = provider.generate(QUANT_SYSTEM_PROMPT, quant_prompt, None)
        quant_context = quant_result.text
        yield {"agent": "quant", "label": "Quant Agent", "output": quant_context}

    prior_outputs = {}
    previous_interaction_id = None
    for name in plan["reasoning_agents"]:
        label = AGENT_LABELS[name]
        system_prompt = SYSTEM_PROMPTS[name]
        user_prompt = build_user_prompt(
            name, query, persona, decisions, prior_outputs, external_context, quant_context
        )
        result = provider.generate(system_prompt, user_prompt, previous_interaction_id)
        prior_outputs[name] = result.text
        previous_interaction_id = result.interaction_id or previous_interaction_id
        yield {"agent": name, "label": label, "output": result.text}

    cited_ids = sorted(set(
        _id for _id in [d["id"] for d in decisions] if _id in prior_outputs["synthesis"]
    ))
    yield {
        "agent": "final",
        "label": "Final Recommendation",
        "output": prior_outputs["synthesis"],
        "citations": cited_ids or [d["id"] for d in decisions[:3]],
    }
