"""
Synthetic persona decision history for the Chronicle demo.
This is fabricated data standing in for a real user's ingested history
(resume, notes, calendar, reflections) that would be built up over time.
"""

PERSONA = {
    "name": "Ananya Rao",
    "current_role": "Senior Backend Engineer",
    "location": "Bengaluru, India",
    "stated_goals": [
        "Become a founding-level engineer or technical co-founder within 3 years",
        "Work on products with direct, visible impact rather than internal tooling",
        "Stay based in India near family while still working on globally relevant problems",
        "Grow technical depth in ML/AI systems, not just backend infra",
    ],
}

# Each decision: what happened, what she chose, why, what happened after,
# and how she felt about it in hindsight. This is the substrate the agents
# reason over instead of generic internet advice.
DECISIONS = [
    {
        "id": "d1",
        "year": 2019,
        "situation": "Offered a stable Senior SDE role at a large MNC in Bengaluru vs. an early engineer role at a 15-person fintech startup.",
        "choice": "Joined the startup.",
        "reasoning_at_time": "Wanted to learn how a product is built end-to-end, not just own a small backend slice.",
        "outcome": "Startup grew to 120 people in 3 years; she ended up owning the payments infra end-to-end.",
        "satisfaction": "high",
        "reflection": "Consistently reports that ownership and breadth mattered more to her than brand-name stability.",
    },
    {
        "id": "d2",
        "year": 2020,
        "situation": "Startup offered a fully remote US relocation package (onsite in New York) during a growth phase.",
        "choice": "Declined, stayed in Bengaluru.",
        "reasoning_at_time": "Aging parents, and felt the India market itself was the more interesting long-term problem.",
        "outcome": "Took on India-market ownership instead; grew into a leadership-track IC role locally.",
        "satisfaction": "high",
        "reflection": "Family proximity and 'being where the interesting problem is' outweighed prestige of relocation, even under pressure to say yes.",
    },
    {
        "id": "d3",
        "year": 2021,
        "situation": "Asked to move from backend infra work onto a brand-new, high-risk ML recommendation team with unclear scope.",
        "choice": "Took the ML team move.",
        "reasoning_at_time": "Backend work had plateaued in learning; ML felt uncomfortable but generative.",
        "outcome": "First 4 months were rocky (unclear scope, imposter syndrome), but she became the team's most senior ML engineer within a year.",
        "satisfaction": "high, after initial regret",
        "reflection": "Pattern: her early discomfort in a role is a weak signal of failure and a strong signal she's actually stretching.",
    },
    {
        "id": "d4",
        "year": 2022,
        "situation": "A well-funded, high-profile startup offered a Staff Engineer title and a 25% pay bump to build internal developer tooling.",
        "choice": "Declined the offer, stayed at current company.",
        "reasoning_at_time": "The work itself was internal tooling with no external user impact, despite the better title/comp.",
        "outcome": "Turned down title and money; six months later led the launch of a customer-facing ML feature that shipped to production.",
        "satisfaction": "high",
        "reflection": "Repeated pattern: she consistently regrets roles chosen for title/comp over visible product impact, even when she doesn't act on that regret until later.",
    },
    {
        "id": "d5",
        "year": 2023,
        "situation": "Considered leaving to co-found a startup with two former colleagues; had to choose between joining pre-funding or waiting for traction.",
        "choice": "Stayed employed, advised informally instead of joining pre-funding.",
        "reasoning_at_time": "Wanted more technical depth in ML systems before taking on founder-level risk with no runway.",
        "outcome": "The startup struggled to find product-market fit and pivoted twice within a year.",
        "satisfaction": "mixed",
        "reflection": "She still second-guesses this one — the caution was rational, but she notes a pattern of choosing 'depth first' when the real gap might have been risk tolerance, not skill.",
    },
    {
        "id": "d6",
        "year": 2024,
        "situation": "Given a choice between managing a 5-person team (people-management track) or staying IC as a tech lead on a smaller, harder problem.",
        "choice": "Stayed IC / tech lead.",
        "reasoning_at_time": "Enjoyed being closest to the hardest technical problems; management felt like it would pull her away from that.",
        "outcome": "Became the go-to person for the org's hardest ML infra problems; also noted she missed having more org-wide influence.",
        "satisfaction": "high on technical fulfillment, moderate on influence/visibility",
        "reflection": "Consistent pattern: technical depth wins over scope/influence when forced to choose, but she's started to want both.",
    },
    {
        "id": "d7",
        "year": 2025,
        "situation": "Company offered a lateral move to a founding role on a brand-new AI product line inside the company (high risk, could be shut down in a year).",
        "choice": "Took it.",
        "reasoning_at_time": "Directly matched her stated goal of founding-level ownership, and it was internal so lower personal financial risk than an external startup.",
        "outcome": "Too recent to fully evaluate, but early traction is positive and she has direct customer contact for the first time.",
        "satisfaction": "high so far",
        "reflection": "This decision is the closest yet to her stated 3-year goal; represents the clearest data point on what 'founding-level ownership with acceptable risk' looks like for her.",
    },
]


def get_persona_context() -> dict:
    return {"persona": PERSONA, "decisions": DECISIONS}
