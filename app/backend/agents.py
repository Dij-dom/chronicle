"""
Managed-agents style pipeline: four specialized passes over the persona's
decision history, each building on the last, culminating in a grounded
recommendation. This is the part of Chronicle that has to be genuinely
visible hand-off -- not a single retrieve+generate call -- to stay clear of
the "basic RAG application" anti-pattern.
"""

from dataclasses import dataclass, field
from typing import Callable, Optional

from llm_provider import LLMProvider
from seed_data import get_persona_context


def _format_decisions(decisions) -> str:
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


@dataclass
class AgentStep:
    name: str
    label: str
    output: str = ""


PIPELINE = [
    {"name": "pattern", "label": "Pattern Agent"},
    {"name": "goal_alignment", "label": "Goal Alignment Agent"},
    {"name": "devils_advocate", "label": "Devil's Advocate Agent"},
    {"name": "synthesis", "label": "Synthesis Agent"},
]

SYSTEM_PROMPTS = {
    "pattern": (
        "You are the Pattern Agent inside Chronicle, a decision-support system. "
        "Mine the given decision history for recurring behavioral patterns relevant "
        "to the current dilemma. Cite specific decision IDs as evidence. Be concise."
    ),
    "goal_alignment": (
        "You are the Goal Alignment Agent inside Chronicle. Given the person's stated "
        "long-term goals and their decision history, assess how well each option in the "
        "current dilemma aligns with those goals. Cite specific decision IDs. Be concise."
    ),
    "devils_advocate": (
        "You are the Devil's Advocate Agent inside Chronicle. Your job is to challenge "
        "the emerging consensus from the other agents. Surface risks, blind spots, or "
        "counter-examples from the decision history that complicate the obvious answer. "
        "Be direct and specific, cite decision IDs."
    ),
    "synthesis": (
        "You are the Synthesis Agent inside Chronicle. You receive the outputs of the "
        "Pattern, Goal Alignment, and Devil's Advocate agents. Produce a single grounded "
        "recommendation for the person's current dilemma, explicitly citing which past "
        "decisions the recommendation is grounded in. Do not give generic advice -- every "
        "claim must trace back to their own history."
    ),
}


def build_user_prompt(step_name: str, query: str, persona, decisions, prior_outputs: dict) -> str:
    header = (
        f"PERSONA: {persona['name']}, {persona['current_role']}, {persona['location']}\n"
        f"STATED GOALS:\n" + "\n".join(f"- {g}" for g in persona["stated_goals"]) + "\n\n"
        f"DECISION HISTORY:\n{_format_decisions(decisions)}\n\n"
        f"CURRENT DILEMMA: {query}\n\n"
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


def run_pipeline(provider: LLMProvider, query: str):
    """
    Generator that yields (step_dict) as each agent finishes, so the caller
    (FastAPI SSE endpoint) can stream progress to the frontend in real time
    instead of waiting for the whole pipeline to complete.
    """
    ctx = get_persona_context()
    persona, decisions = ctx["persona"], ctx["decisions"]

    prior_outputs = {}
    for step in PIPELINE:
        name, label = step["name"], step["label"]
        system_prompt = SYSTEM_PROMPTS[name]
        user_prompt = build_user_prompt(name, query, persona, decisions, prior_outputs)
        output = provider.generate(system_prompt, user_prompt)
        prior_outputs[name] = output
        yield {"agent": name, "label": label, "output": output}

    cited_ids = sorted(set(
        _id for _id in [d["id"] for d in decisions] if _id in prior_outputs["synthesis"]
    ))
    yield {
        "agent": "final",
        "label": "Final Recommendation",
        "output": prior_outputs["synthesis"],
        "citations": cited_ids or [d["id"] for d in decisions[:3]],
    }
