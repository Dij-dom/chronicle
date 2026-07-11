"""
Identity bootstrap for the Ananya Rao demo persona -- name, role, and stated
goals only. Deliberately does NOT include a hardcoded decision history: that
would let the demo persona's grounding data bypass the Data Ingestion Agent
entirely, which defeats the actual point of the system. Ananya's decisions
come from the exact same place a real user's would: real documents
(demo_assets/journals/*.txt, demo_assets/resume.pdf) processed through
extract_decisions_from_document(), uploaded to her connected Drive and
synced by the Ingestion Agent like anyone else's.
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
