"""
Profile Agent: resolves a phone number to a person's profile before anything
else runs. This is a mandatory bootstrap step, not an optional delegation --
the Orchestrator itself needs a resolved persona (name, goals) to plan
against, so identity resolution has to happen before planning, not be a
choice the planner makes. Deliberately not an LLM call: "does this phone
number have a record" is a deterministic lookup, not a judgment call.
"""

from store import DEMO_PHONE_NUMBER, get_persona_context, profile_exists, reset_demo_identity


def resolve_profile(phone_number: str) -> dict:
    """
    Returns {"persona": ..., "decisions": [...]} for a known phone number.
    Raises ValueError for an unrecognized number that isn't the demo
    identity -- the caller (main.py) is expected to have already onboarded
    that number via /api/onboarding/start before asking a dilemma.
    """
    if phone_number == DEMO_PHONE_NUMBER and not profile_exists(phone_number):
        reset_demo_identity()
    if not profile_exists(phone_number):
        raise ValueError(f"No profile registered for {phone_number} -- onboard first")
    return get_persona_context(phone_number)
