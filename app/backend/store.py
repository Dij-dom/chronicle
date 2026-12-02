"""
Per-user decision store, backed by Postgres (db.py + models.py) and keyed by
phone number.

The seed data in seed_data.py is only the bootstrap for the demo persona
(Ananya, under DEMO_PHONE_NUMBER). Chronicle's actual differentiation from a
one-shot "paste your context into any LLM" tool is that this store
accumulates real state across sessions, per real person: documents ingested
via upload or Drive get turned into new decision entries here, so future
dilemmas get reasoned against a person's real, growing history -- not a
fixed fictional snapshot, and not shared with anyone else's history either.
"""

import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select

from db import get_session
from models import Decision, DriveToken, IngestedDriveFile, Profile, Recommendation
from seed_data import PERSONA

DEMO_PHONE_NUMBER = "0000000000"  # fixed identity for the rehearsed Ananya demo


def _slugify(source: str) -> str:
    """'drive:journal_2022.txt' / 'upload:resume.pdf' -> 'journal_2022' / 'resume'."""
    name = source.split(":", 1)[-1]
    stem = Path(name).stem
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", stem).strip("_").lower()
    return slug or "doc"


def _decision_to_dict(d: Decision) -> dict:
    return {
        "id": d.id,
        "year": d.year,
        "situation": d.situation,
        "choice": d.choice,
        "reasoning_at_time": d.reasoning_at_time,
        "outcome": d.outcome,
        "satisfaction": d.satisfaction,
        "reflection": d.reflection,
        "source": d.source,
    }


def profile_exists(phone_number: str) -> bool:
    with get_session() as session:
        return session.get(Profile, phone_number) is not None


def get_persona_context(phone_number: str) -> dict:
    if not profile_exists(phone_number):
        if phone_number == DEMO_PHONE_NUMBER:
            reset_demo_identity()
        else:
            raise ValueError(f"No profile for {phone_number}")

    with get_session() as session:
        p = session.get(Profile, phone_number)
        persona = {
            "name": p.name,
            "agent_name": p.agent_name,
            "age": p.age,
            "gender": p.gender,
            "current_role": p.current_role,
            "location": p.location,
            "stated_goals": p.stated_goals,
        }

        rows = session.scalars(
            select(Decision).where(Decision.phone_number == phone_number).order_by(Decision.seq)
        ).all()
        decisions = [_decision_to_dict(d) for d in rows]

    return {"persona": persona, "decisions": decisions}


def add_decisions(phone_number: str, new_entries: list[dict], source: str) -> list[dict]:
    """
    Append newly extracted decisions, IDed by the source document's filename
    (e.g. "journal_2022", "resume") rather than an opaque d1/d2/... counter --
    citations should trace directly to the real file a claim came from.
    """
    with get_session() as session:
        existing_ids = set(
            session.scalars(
                select(Decision.id).where(Decision.phone_number == phone_number)
            ).all()
        )
        base_slug = _slugify(source)

        added = []
        for i, entry in enumerate(new_entries):
            slug = base_slug if len(new_entries) == 1 else f"{base_slug}_{i + 1}"
            candidate, n = slug, 2
            while candidate in existing_ids:  # same filename ingested more than once
                candidate = f"{slug}_{n}"
                n += 1
            existing_ids.add(candidate)

            row = dict(entry)
            row["id"] = candidate
            row["source"] = source
            row.setdefault("year", None)
            session.add(Decision(phone_number=phone_number, **row))
            added.append(row)
        return added


def reset_demo_identity() -> None:
    """
    Demo safety valve: (re)creates the Ananya profile's IDENTITY only (name,
    goals) -- no decisions. Her decision history is not hardcoded here; it
    comes from the same Data Ingestion Agent every user goes through, run
    against her connected Drive (see main.py's /api/store/reset, which calls
    this then triggers a real ingestion sync).
    """
    with get_session() as session:
        session.query(Profile).filter(Profile.phone_number == DEMO_PHONE_NUMBER).delete()
        session.query(Decision).filter(Decision.phone_number == DEMO_PHONE_NUMBER).delete()
        session.query(IngestedDriveFile).filter(
            IngestedDriveFile.phone_number == DEMO_PHONE_NUMBER
        ).delete()
        session.query(Recommendation).filter(
            Recommendation.phone_number == DEMO_PHONE_NUMBER
        ).delete()
        session.add(
            Profile(
                phone_number=DEMO_PHONE_NUMBER,
                name=PERSONA["name"],
                agent_name="Chronicle",
                age=None,
                gender="",
                current_role=PERSONA["current_role"],
                location=PERSONA["location"],
                stated_goals=PERSONA["stated_goals"],
            )
        )


def start_fresh_profile(
    phone_number: str, user_name: str, agent_name: str, age, gender: str, long_term_goal: str
) -> dict:
    """
    Onboarding for a genuinely new user: a real (empty-history) profile under
    their own phone number. Decisions start at zero -- there is no fictional
    bootstrap here, only whatever gets ingested from here on.
    """
    goals = [g.strip() for g in long_term_goal.splitlines() if g.strip()]
    with get_session() as session:
        existing = session.get(Profile, phone_number)
        if existing:
            existing.name = user_name.strip()
            existing.agent_name = agent_name.strip() or "Chronicle"
            existing.age = age
            existing.gender = gender.strip()
            existing.stated_goals = goals
        else:
            session.add(
                Profile(
                    phone_number=phone_number,
                    name=user_name.strip(),
                    agent_name=agent_name.strip() or "Chronicle",
                    age=age,
                    gender=gender.strip(),
                    current_role="",
                    location="",
                    stated_goals=goals,
                )
            )
    return get_persona_context(phone_number)


def get_ingested_drive_file_ids(phone_number: str) -> set:
    with get_session() as session:
        return set(
            session.scalars(
                select(IngestedDriveFile.file_id).where(
                    IngestedDriveFile.phone_number == phone_number
                )
            ).all()
        )


def mark_drive_file_ingested(phone_number: str, file_id: str) -> None:
    with get_session() as session:
        existing = session.get(IngestedDriveFile, {"phone_number": phone_number, "file_id": file_id})
        if not existing:
            session.add(IngestedDriveFile(phone_number=phone_number, file_id=file_id))


def has_source(phone_number: str, source: str) -> bool:
    """
    Dedupe by source string (e.g. "drive:resume.pdf"), not just Drive file
    ID -- re-uploading a same-named file to Drive gets a brand new file ID
    from Google, which file-ID-based tracking alone won't recognize as a
    repeat, and would otherwise re-extract and accumulate duplicate decisions
    every time the same document is re-synced.
    """
    with get_session() as session:
        row = session.scalars(
            select(Decision.id)
            .where(Decision.phone_number == phone_number, Decision.source == source)
            .limit(1)
        ).first()
        return row is not None


def save_recommendation(phone_number: str, dilemma: str, recommendation: str, citations: list) -> str:
    """
    Persists every recommendation Chronicle gives -- the prerequisite for the
    outcome feedback loop. A recommendation nobody ever asks about again is
    fine; the point is that the option to close the loop always exists.
    """
    rec_id = uuid.uuid4().hex[:12]
    with get_session() as session:
        session.add(
            Recommendation(
                phone_number=phone_number,
                id=rec_id,
                dilemma=dilemma,
                recommendation=recommendation,
                citations=citations or [],
                created_at=datetime.now(timezone.utc),
                resolved=False,
            )
        )
    return rec_id


def get_pending_recommendations(phone_number: str) -> list[dict]:
    with get_session() as session:
        rows = session.scalars(
            select(Recommendation)
            .where(Recommendation.phone_number == phone_number, Recommendation.resolved.is_(False))
            .order_by(Recommendation.created_at.desc())
        ).all()
        return [
            {
                "id": r.id,
                "dilemma": r.dilemma,
                "recommendation": r.recommendation,
                "citations": r.citations,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]


def resolve_recommendation(
    phone_number: str, rec_id: str, what_you_did: str, what_happened: str,
    satisfaction: str, reflection: str,
) -> dict:
    """
    Closes the loop: turns a past recommendation + its real-world outcome
    into a new decision entry, sourced distinctly from ingested documents so
    it's traceable as Chronicle's own track record, not something extracted
    from a file. This is what lets *future* dilemmas be grounded not just in
    a person's pre-Chronicle history, but in how Chronicle's own advice
    actually played out for them.
    """
    with get_session() as session:
        rec = session.get(Recommendation, {"phone_number": phone_number, "id": rec_id})
        if not rec:
            raise ValueError("No such recommendation")
        dilemma, recommendation = rec.dilemma, rec.recommendation
        rec.resolved = True

    # add_decisions() opens its own session -- called outside the block
    # above so the two writes don't hold overlapping transactions
    entry = {
        "situation": dilemma,
        "choice": what_you_did,
        "reasoning_at_time": f"Chronicle recommended: {recommendation[:200]}",
        "outcome": what_happened,
        "satisfaction": satisfaction,
        "reflection": reflection or "",
        "year": datetime.now(timezone.utc).year,
    }
    # source is plain "outcome" (not the rec_id) so the resulting citation ID
    # reads as "outcome" / "outcome_2" -- consistent with the readable,
    # filename-style IDs everywhere else, not a raw hex UUID
    added = add_decisions(phone_number, [entry], source="outcome")
    return added[0]
