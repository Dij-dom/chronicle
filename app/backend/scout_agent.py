"""
Scout Agent: goes out and researches the real-world context of whatever
specific thing is named in a dilemma -- a company and role, a medical
procedure, a city to relocate to, an investment -- that the person's own
decision history cannot supply. Domain-agnostic by design: Chronicle's
architecture isn't career-specific, this hackathon's demo just applies it
to career decisions first. The agent infers what "external context" means
per situation rather than assuming career/comp facts are always relevant.

Deliberately built on the actual Managed Agents product (Antigravity via
client.agents.create(base_agent="antigravity-preview-05-2026")) rather than
the plain Interactions API model-mode the four debate agents use. Antigravity
overrides custom system_instruction with its own autonomous reasoning style
(verified experimentally -- a "reply with exactly X" instruction came back
as a philosophical essay), which is a liability for the format-constrained
debate agents but the right fit here: an open-ended research task is exactly
what a general-purpose autonomous agent is for, and it performs well at it
(specific, quantified output) once given a real objective instead of a
rigid instruction to fight against.
"""

import os
import re

AGENT_ID = "chronicle-scout-agent"
BASE_AGENT = "antigravity-preview-05-2026"

_agent_ready = False


def _ensure_agent(client) -> None:
    global _agent_ready
    if _agent_ready:
        return
    try:
        client.agents.get(AGENT_ID)
    except Exception:
        client.agents.create(
            id=AGENT_ID,
            base_agent=BASE_AGENT,
            description=(
                "Researches the real-world context of whatever specific thing is named in a "
                "person's dilemma -- a company, a place, a procedure, a program -- to give the "
                "reasoning agents external facts they cannot look up themselves."
            ),
        )
    _agent_ready = True


def _summarize(text: str, max_sentences: int = 3, max_words: int = 75) -> str:
    """
    Hard guarantee on top of the prompt-level length ask: Antigravity is known
    to override instructions and drift into essay-length output (see module
    docstring), so truncation can't rely on the model actually complying.
    """
    sentences = re.split(r"(?<=[.!?])\s+", text.strip())
    summary = " ".join(sentences[:max_sentences])
    words = summary.split()
    if len(words) > max_words:
        summary = " ".join(words[:max_words]).rstrip(",.;:") + "..."
    return summary


def run_scout_agent(query: str) -> str:
    from google import genai

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    _ensure_agent(client)

    response = client.interactions.create(
        agent=AGENT_ID,
        input=(
            f"A person is facing this dilemma: {query}\n\n"
            "Research the realistic external facts relevant to whatever specific thing is named "
            "-- a company and role, a place, a program, a procedure, an investment, anything "
            "concrete the dilemma mentions. Infer what actually matters for this particular "
            "situation (e.g. comp/equity norms for a career move, success/risk rates for a "
            "health decision, cost and logistics for a relocation) rather than assuming one "
            "fixed set of facts always applies.\n\n"
            "Then compress it down to the 2-3 numbers or facts that actually matter most for "
            "this decision -- not an exhaustive research dump. Final answer: a tight 3-sentence "
            "summary, no more than 70 words total, plain prose, no headers, no bullet lists, no "
            "bold text, no generic advice platitudes."
        ),
        environment={"type": "remote", "network": "disabled"},
        stream=False,
    )
    return _summarize(response.output_text)
