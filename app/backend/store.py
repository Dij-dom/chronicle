"""
Per-user decision store, backed by SQLite (db.py) and keyed by phone number.

The seed data in seed_data.py is only the bootstrap for the demo persona
(Ananya, under DEMO_PHONE_NUMBER). Chronicle's actual differentiation from a
one-shot "paste your context into any LLM" tool is that this store
accumulates real state across sessions, per real person: documents ingested
via upload or Drive get turned into new decision entries here, so future
dilemmas get reasoned against a person's real, growing history -- not a
fixed fictional snapshot, and not shared with anyone else's history either.
"""

import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

from db import get_conn
from seed_data import PERSONA

DEMO_PHONE_NUMBER = "0000000000"  # fixed identity for the rehearsed Ananya demo


def _slugify(source: str) -> str:
    """'drive:journal_2022.txt' / 'upload:resume.pdf' -> 'journal_2022' / 'resume'."""
    name = source.split(":", 1)[-1]
    stem = Path(name).stem
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", stem).strip("_").lower()
    return slug or "doc"


def profile_exists(phone_number: str) -> bool:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT 1 FROM profiles WHERE phone_number = ?", (phone_number,)
        ).fetchone()
        return row is not None


def get_persona_context(phone_number: str) -> dict:
    if not profile_exists(phone_number):
        if phone_number == DEMO_PHONE_NUMBER:
            reset_demo_identity()
        else:
            raise ValueError(f"No profile for {phone_number}")

    with get_conn() as conn:
        p = conn.execute(
            "SELECT * FROM profiles WHERE phone_number = ?", (phone_number,)
        ).fetchone()
        persona = {
            "name": p["name"],
            "agent_name": p["agent_name"],
            "age": p["age"],
            "gender": p["gender"],
            "current_role": p["current_role"],
            "location": p["location"],
            "stated_goals": json.loads(p["stated_goals"]),
        }

        rows = conn.execute(
            "SELECT * FROM decisions WHERE phone_number = ? ORDER BY rowid", (phone_number,)
        ).fetchall()
        decisions = [
            {
                "id": r["id"],
                "year": r["year"],
                "situation": r["situation"],
                "choice": r["choice"],
                "reasoning_at_time": r["reasoning_at_time"],
                "outcome": r["outcome"],
                "satisfaction": r["satisfaction"],
                "reflection": r["reflection"],
                "source": r["source"],
            }
            for r in rows
        ]

    return {"persona": persona, "decisions": decisions}


def add_decisions(phone_number: str, new_entries: list[dict], source: str) -> list[dict]:
    """
    Append newly extracted decisions, IDed by the source document's filename
    (e.g. "journal_2022", "resume") rather than an opaque d1/d2/... counter --
    citations should trace directly to the real file a claim came from.
    """
    with get_conn() as conn:
        existing_ids = {
            r["id"]
            for r in conn.execute(
                "SELECT id FROM decisions WHERE phone_number = ?", (phone_number,)
            ).fetchall()
        }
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
            conn.execute(
                "INSERT INTO decisions (phone_number, id, year, situation, choice, "
                "reasoning_at_time, outcome, satisfaction, reflection, source) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    phone_number, row["id"], row["year"], row["situation"], row["choice"],
                    row["reasoning_at_time"], row["outcome"], row["satisfaction"],
                    row["reflection"], row["source"],
                ),
            )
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
    with get_conn() as conn:
        conn.execute("DELETE FROM profiles WHERE phone_number = ?", (DEMO_PHONE_NUMBER,))
        conn.execute("DELETE FROM decisions WHERE phone_number = ?", (DEMO_PHONE_NUMBER,))
        conn.execute("DELETE FROM ingested_drive_files WHERE phone_number = ?", (DEMO_PHONE_NUMBER,))
        conn.execute("DELETE FROM recommendations WHERE phone_number = ?", (DEMO_PHONE_NUMBER,))
        conn.execute(
            "INSERT INTO profiles (phone_number, name, agent_name, age, gender, "
            "current_role, location, stated_goals) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                DEMO_PHONE_NUMBER, PERSONA["name"], "Chronicle", None, "",
                PERSONA["current_role"], PERSONA["location"], json.dumps(PERSONA["stated_goals"]),
            ),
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
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO profiles (phone_number, name, agent_name, age, gender, "
            "current_role, location, stated_goals) VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(phone_number) DO UPDATE SET name=excluded.name, "
            "agent_name=excluded.agent_name, age=excluded.age, gender=excluded.gender, "
            "stated_goals=excluded.stated_goals",
            (
                phone_number, user_name.strip(), agent_name.strip() or "Chronicle", age,
                gender.strip(), "", "", json.dumps(goals),
            ),
        )
    return get_persona_context(phone_number)


def get_ingested_drive_file_ids(phone_number: str) -> set:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT file_id FROM ingested_drive_files WHERE phone_number = ?", (phone_number,)
        ).fetchall()
        return {r["file_id"] for r in rows}


def mark_drive_file_ingested(phone_number: str, file_id: str) -> None:
    with get_conn() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO ingested_drive_files (phone_number, file_id) VALUES (?, ?)",
            (phone_number, file_id),
        )


def has_source(phone_number: str, source: str) -> bool:
    """
    Dedupe by source string (e.g. "drive:resume.pdf"), not just Drive file
    ID -- re-uploading a same-named file to Drive gets a brand new file ID
    from Google, which file-ID-based tracking alone won't recognize as a
    repeat, and would otherwise re-extract and accumulate duplicate decisions
    every time the same document is re-synced.
    """
    with get_conn() as conn:
        row = conn.execute(
            "SELECT 1 FROM decisions WHERE phone_number = ? AND source = ? LIMIT 1",
            (phone_number, source),
        ).fetchone()
        return row is not None


def save_recommendation(phone_number: str, dilemma: str, recommendation: str, citations: list) -> str:
    """
    Persists every recommendation Chronicle gives -- the prerequisite for the
    outcome feedback loop. A recommendation nobody ever asks about again is
    fine; the point is that the option to close the loop always exists.
    """
    rec_id = uuid.uuid4().hex[:12]
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO recommendations (phone_number, id, dilemma, recommendation, "
            "citations, created_at, resolved) VALUES (?, ?, ?, ?, ?, ?, 0)",
            (
                phone_number, rec_id, dilemma, recommendation,
                json.dumps(citations or []), datetime.now(timezone.utc).isoformat(),
            ),
        )
    return rec_id


def get_pending_recommendations(phone_number: str) -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, dilemma, recommendation, citations, created_at FROM recommendations "
            "WHERE phone_number = ? AND resolved = 0 ORDER BY created_at DESC",
            (phone_number,),
        ).fetchall()
        return [
            {
                "id": r["id"],
                "dilemma": r["dilemma"],
                "recommendation": r["recommendation"],
                "citations": json.loads(r["citations"] or "[]"),
                "created_at": r["created_at"],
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
    with get_conn() as conn:
        row = conn.execute(
            "SELECT dilemma, recommendation FROM recommendations "
            "WHERE phone_number = ? AND id = ?",
            (phone_number, rec_id),
        ).fetchone()
        if not row:
            raise ValueError("No such recommendation")
        dilemma, recommendation = row["dilemma"], row["recommendation"]

        conn.execute(
            "UPDATE recommendations SET resolved = 1 WHERE phone_number = ? AND id = ?",
            (phone_number, rec_id),
        )

    # add_decisions() opens its own connection -- called outside the block
    # above so the two writes don't hold overlapping sqlite3 connections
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
