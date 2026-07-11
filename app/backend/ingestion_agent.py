"""
Data Ingestion Agent: pulls eligible files from the connected Google Drive,
runs each through the extraction pipeline, and appends genuinely new
decisions to the persistent store. Callable directly (the manual "Sync
Drive" button) or delegated to by the Orchestrator Agent when it decides
fresh grounding data should be pulled in before reasoning -- same agent,
two different callers, which is the point: it's a real tool other agents
can invoke, not a UI-only action.
"""

import drive_auth
from ingestion import extract_decisions_from_document
from store import (
    add_decisions,
    get_ingested_drive_file_ids,
    get_persona_context,
    has_source,
    mark_drive_file_ingested,
)

# Skip file types the extraction pipeline isn't built for (video/audio/archives) --
# keeps a run bounded and predictable rather than hanging on a large video.
SKIP_MIME_PREFIXES = ("video/", "audio/", "application/zip")
MAX_SYNC_FILES = 10


def count_unsynced_files(phone_number: str) -> int:
    """Cheap check the Orchestrator uses to decide whether delegation is worth it."""
    if not drive_auth.is_connected(phone_number):
        return 0
    already = get_ingested_drive_file_ids(phone_number)
    try:
        files = drive_auth.list_files(phone_number, limit=MAX_SYNC_FILES)
    except Exception:
        return 0
    return sum(
        1
        for f in files
        if f["id"] not in already and not f["mimeType"].startswith(SKIP_MIME_PREFIXES)
    )


def run_ingestion_agent(phone_number: str) -> dict:
    if not drive_auth.is_connected(phone_number):
        return {"added": [], "skipped": [], "failed": []}

    already_ingested = get_ingested_drive_file_ids(phone_number)
    files = drive_auth.list_files(phone_number, limit=MAX_SYNC_FILES)

    added, skipped, failed = [], [], []
    for f in files:
        source = f"drive:{f['name']}"
        if (
            f["id"] in already_ingested
            or f["mimeType"].startswith(SKIP_MIME_PREFIXES)
            or has_source(phone_number, source)
        ):
            skipped.append(f["name"])
            mark_drive_file_ingested(phone_number, f["id"])  # cover the new file id too
            continue
        try:
            data, effective_mime = drive_auth.fetch_file(phone_number, f["id"], f["mimeType"])
            entries = extract_decisions_from_document(
                filename=f["name"],
                data=data,
                mime_type=effective_mime,
                # re-fetched per file so later files in the same batch dedupe
                # against decisions added earlier in this same run
                existing_decisions=get_persona_context(phone_number)["decisions"],
            )
            if entries:
                added.extend(add_decisions(phone_number, entries, source=f"drive:{f['name']}"))
            mark_drive_file_ingested(phone_number, f["id"])
        except Exception as e:
            failed.append({"name": f["name"], "error": str(e)})

    return {"added": added, "skipped": skipped, "failed": failed}
