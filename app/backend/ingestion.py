"""
Turns a real document (resume, journal entry, offer/rejection email, PDF) into
structured decision entries matching the seed_data schema, via a direct
multimodal Gemini call. This is a one-off extraction task, not part of the
four-agent debate, so it deliberately bypasses the Interactions-API pipeline
in agents.py and calls the plain, stable models.generate_content endpoint.
"""

import json
import os

EXTRACTION_INSTRUCTION = (
    "You are the Ingestion Agent inside Chronicle. Read this document and extract any "
    "real career/life decisions it describes or implies -- a choice made, why, what "
    "happened, and how the person felt about it. Only extract things that are clearly "
    "grounded in the document; do not invent decisions.\n\n"
    "You will also be given the person's EXISTING decision history. Do not extract a "
    "decision that substantially duplicates one already in that history, even if this "
    "document phrases it differently (e.g. a resume bullet restating a decision already "
    "captured from a journal entry). Only extract decisions that add genuinely new "
    "information -- a new choice, or meaningfully new detail not already captured. If "
    "everything in the document is already covered by the existing history, return [].\n\n"
    "Return a JSON array, each item with exactly these fields: situation (string), choice "
    "(string), reasoning_at_time (string), outcome (string), satisfaction (one of: high, "
    "mixed, low), reflection (string), year (4-digit int or null if unknown)."
)


def _format_existing_decisions(existing_decisions: list[dict]) -> str:
    if not existing_decisions:
        return "(none yet)"
    return "\n".join(
        f"[{d['id']}] ({d.get('year', '?')}) {d['situation']} -> {d['choice']}"
        for d in existing_decisions
    )


def extract_decisions_from_document(
    filename: str, data: bytes, mime_type: str, existing_decisions: list[dict] = ()
) -> list[dict]:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    existing_summary = _format_existing_decisions(list(existing_decisions))

    last_error = None
    for attempt in range(2):  # JSON mode occasionally emits malformed output; one retry is cheap
        response = client.models.generate_content(
            model="gemini-3.5-flash",
            contents=[
                types.Part.from_bytes(data=data, mime_type=mime_type),
                f"Filename: {filename}\n\nEXISTING DECISION HISTORY:\n{existing_summary}",
            ],
            config={
                "system_instruction": EXTRACTION_INSTRUCTION,
                "response_mime_type": "application/json",
            },
        )
        try:
            entries = json.loads(response.text)
            return entries if isinstance(entries, list) else []
        except json.JSONDecodeError as e:
            last_error = e

    raise last_error
