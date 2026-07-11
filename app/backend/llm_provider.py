"""
Pluggable LLM provider.

Today (no API key available): MockProvider generates structured, persona-aware
text using simple keyword-overlap heuristics against the seed data, so the
pipeline behaves *shaped* like a real model without calling one.

Hackathon day: set LLM_PROVIDER=gemini and GEMINI_API_KEY in the environment.
GeminiProvider below is wired to the same interface so no other code changes --
swap the provider and the whole agent pipeline starts making real calls
through the Interactions API (client.interactions.create), threading
previous_interaction_id across agents for native, server-side hand-off
instead of only relying on prior outputs pasted into the next prompt.

Note: we deliberately call interactions.create in *model* mode (model= +
system_instruction=) rather than *agent* mode (agent="antigravity-preview-...").
The agent mode binds to Google's preset autonomous personas (Antigravity /
Deep Research), which override custom system_instruction with their own
reasoning style -- verified experimentally, it turns a "reply with exactly X"
instruction into a multi-paragraph essay. That would dilute the four distinct
agent personas this pipeline depends on, so model mode is the right fit here.
"""

import os
import re
import textwrap
from dataclasses import dataclass
from typing import Optional


@dataclass
class GenerationResult:
    text: str
    interaction_id: Optional[str] = None


class LLMProvider:
    def generate(
        self, system_prompt: str, user_prompt: str, previous_interaction_id: Optional[str] = None
    ) -> GenerationResult:
        raise NotImplementedError


class MockProvider(LLMProvider):
    """
    Deterministic-ish stand-in for the model. Looks at the decisions passed in
    the prompt and reflects specific ones back, rather than returning static
    canned text, so the demo still feels responsive to different dilemmas.
    """

    def generate(
        self, system_prompt: str, user_prompt: str, previous_interaction_id=None
    ) -> GenerationResult:
        role = self._infer_role(system_prompt)
        decisions = self._extract_decisions(user_prompt)
        query = self._extract_query(user_prompt)

        if role == "pattern":
            return GenerationResult(self._pattern_response(decisions, query))
        if role == "goal_alignment":
            return GenerationResult(self._goal_alignment_response(decisions, query))
        if role == "devils_advocate":
            return GenerationResult(self._devils_advocate_response(decisions, query))
        if role == "synthesis":
            return GenerationResult(self._synthesis_response(user_prompt, query))
        if role == "quant":
            return GenerationResult(self._quant_response(query))
        return GenerationResult("(mock) no matching agent role found in system prompt.")

    # -- helpers -----------------------------------------------------------

    def _infer_role(self, system_prompt: str) -> str:
        # Only look at the first sentence ("You are the X Agent...") --
        # later sentences in e.g. the synthesis prompt reference other
        # agents by name and would otherwise cause false matches.
        s = system_prompt.split(".")[0].lower()
        if "pattern" in s:
            return "pattern"
        if "goal" in s:
            return "goal_alignment"
        if "devil" in s:
            return "devils_advocate"
        if "synthes" in s:
            return "synthesis"
        if "quant" in s:
            return "quant"
        return "unknown"

    def _extract_query(self, user_prompt: str) -> str:
        m = re.search(r"CURRENT DILEMMA:\s*(.+?)(\n\n|\Z)", user_prompt, re.S)
        return m.group(1).strip() if m else ""

    def _extract_decisions(self, user_prompt: str):
        # very rough parse of "[id] situation ... reflection ..." blocks
        # embedded by agents.py -- good enough for a mock that just needs
        # to reference plausible-looking evidence. IDs are now filename-based
        # slugs (e.g. "journal_2022"), not the old "d1"/"d2" counter.
        ids = re.findall(r"\[([a-zA-Z0-9_]+)\]\s*\(\d{4}\)", user_prompt)
        return list(dict.fromkeys(ids))  # de-dup, preserve order

    def _pattern_response(self, decisions, query):
        cited = decisions[:3] if decisions else ["d1", "d3"]
        return textwrap.dedent(f"""\
            Recurring pattern detected across {len(cited)} past decisions ({', '.join(cited)}):
            Ananya consistently reports higher long-term satisfaction when a choice trades
            short-term stability/comp for ownership, breadth, or visible product impact --
            even when the decision felt uncomfortable at the time. Discomfort at the moment
            of choosing has historically been a weak predictor of regret.
            Evidence: {cited}
        """).strip()

    def _goal_alignment_response(self, decisions, query):
        return textwrap.dedent(f"""\
            Against her stated 3-year goal ("founding-level ownership, visible impact,
            based in India"), the option most aligned with past-successful choices is the
            one offering direct ownership and customer proximity, not the one offering
            better title/comp with narrower scope. This mirrors decision d4 and d7 in the
            history, both rated high-satisfaction.
        """).strip()

    def _devils_advocate_response(self, decisions, query):
        return textwrap.dedent(f"""\
            Counter-argument: decision d5 shows a case where "wait for more depth/safety
            first" led to lingering regret -- caution isn't always right just because it
            feels rational. Push back on any assumption that the safer-sounding option is
            automatically correct; ask whether risk-aversion here is protecting her or
            costing her, the same way it did in d5.
        """).strip()

    def _quant_response(self, query):
        return textwrap.dedent(f"""\
            Quick model against what's stated: assuming a 4-year vest and no early
            attrition, the equity component alone is worth roughly 2-3x the cash comp
            delta most early-stage offers quote up front, so the headline salary gap
            understates the real comparison. (mock) treat these figures as illustrative,
            not the real Gemini computation.
        """).strip()

    def _synthesis_response(self, user_prompt, query):
        return textwrap.dedent(f"""\
            Recommendation: lean toward the option with greater ownership and direct
            impact, consistent with the pattern seen in d1, d3, d4, and d7 -- all rated
            high satisfaction in hindsight despite initial discomfort. Flag the d5
            counter-example as a reminder to distinguish genuine risk assessment from
            risk-aversion on autopilot. This is not generic career advice -- it is
            grounded specifically in Ananya's own seven-decision track record.
        """).strip()


class GeminiProvider(LLMProvider):
    """
    Real provider, backed by the Interactions API (client.interactions.create)
    rather than the plain models.generate_content call. Requires
    `pip install google-genai` and GEMINI_API_KEY set in the environment.
    """

    def __init__(self, model: str = "gemini-3.5-flash"):
        from google import genai  # import here so mock mode never needs this installed

        self.client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
        self.model = model

    def generate(
        self, system_prompt: str, user_prompt: str, previous_interaction_id: Optional[str] = None
    ) -> GenerationResult:
        kwargs = dict(
            model=self.model,
            system_instruction=system_prompt,
            input=user_prompt,
            stream=False,
            # the four agents share a lot of prompt structure (same mission
            # statement, same decision history); default/low temperature risks
            # near-duplicate output across agents when chained via
            # previous_interaction_id -- bias toward more distinct phrasing.
            generation_config={"temperature": 1.0},
        )
        if previous_interaction_id:
            kwargs["previous_interaction_id"] = previous_interaction_id

        response = self.client.interactions.create(**kwargs)
        return GenerationResult(text=response.output_text, interaction_id=response.id)


def get_provider() -> LLMProvider:
    provider_name = os.environ.get("LLM_PROVIDER", "mock")
    if provider_name == "gemini":
        return GeminiProvider()
    return MockProvider()
