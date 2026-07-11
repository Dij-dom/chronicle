import json
import os
import time

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import drive_auth
from agents import run_pipeline
from ingestion import extract_decisions_from_document
from ingestion_agent import run_ingestion_agent
from llm_provider import get_provider
from profile_agent import resolve_profile
from voice import transcribe_audio
from store import (
    DEMO_PHONE_NUMBER,
    add_decisions,
    get_pending_recommendations,
    get_persona_context,
    reset_demo_identity,
    resolve_recommendation,
    save_recommendation,
    start_fresh_profile,
)

app = FastAPI(title="Chronicle - Career Decisions")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class DecisionQuery(BaseModel):
    phone_number: str
    dilemma: str


class OnboardingRequest(BaseModel):
    phone_number: str
    user_name: str
    agent_name: str = ""
    age: int | None = None
    gender: str = ""
    long_term_goal: str


class ResolveOutcomeRequest(BaseModel):
    phone_number: str
    recommendation_id: str
    what_you_did: str
    what_happened: str
    satisfaction: str
    reflection: str = ""


class FeedbackRequest(BaseModel):
    phone_number: str
    text: str


@app.get("/api/persona")
def persona(phone_number: str = DEMO_PHONE_NUMBER):
    try:
        return resolve_profile(phone_number)
    except ValueError:
        raise HTTPException(404, "No profile for this phone number yet -- onboard first")


@app.post("/api/ingest/upload")
async def ingest_upload(phone_number: str, file: UploadFile = File(...)):
    data = await file.read()
    if not data:
        raise HTTPException(400, "Empty file")
    entries = extract_decisions_from_document(
        filename=file.filename,
        data=data,
        mime_type=file.content_type or "application/octet-stream",
        existing_decisions=get_persona_context(phone_number)["decisions"],
    )
    if not entries:
        return {"added": [], "message": "No identifiable decision found in this document."}
    added = add_decisions(phone_number, entries, source=f"upload:{file.filename}")
    return {"added": added}


@app.post("/api/voice/transcribe")
async def voice_transcribe(file: UploadFile = File(...)):
    data = await file.read()
    if not data:
        raise HTTPException(400, "Empty recording")
    text = transcribe_audio(data, file.content_type or "audio/webm")
    return {"text": text}


@app.get("/api/auth/google/status")
def google_auth_status(phone_number: str = DEMO_PHONE_NUMBER):
    configured = bool(
        os.environ.get("GOOGLE_OAUTH_CLIENT_ID") and os.environ.get("GOOGLE_OAUTH_CLIENT_SECRET")
    )
    return {"configured": configured, "connected": configured and drive_auth.is_connected(phone_number)}


@app.get("/api/auth/google/login")
def google_auth_login(phone_number: str):
    return RedirectResponse(drive_auth.start_auth_flow(phone_number))


@app.get("/api/auth/google/callback")
def google_auth_callback(code: str, state: str):
    phone_number = drive_auth.complete_auth_flow(state=state, code=code)
    return RedirectResponse(f"/?drive_connected=1&phone_number={phone_number}")


@app.post("/api/drive/sync-all")
def drive_sync_all(phone_number: str):
    """Manual trigger for the same Data Ingestion Agent the Orchestrator can delegate to."""
    if not drive_auth.is_connected(phone_number):
        raise HTTPException(401, "Google Drive not connected")
    return run_ingestion_agent(phone_number)


@app.post("/api/store/reset")
def store_reset():
    """
    Demo rehearsal safety valve: (re)creates Ananya's identity only, then
    genuinely delegates to the Data Ingestion Agent to rebuild her decision
    history from her connected Drive -- the same real pipeline any other
    user goes through, not a hardcoded shortcut for the demo persona.
    """
    reset_demo_identity()
    if drive_auth.is_connected(DEMO_PHONE_NUMBER):
        run_ingestion_agent(DEMO_PHONE_NUMBER)
    return get_persona_context(DEMO_PHONE_NUMBER)


@app.post("/api/onboarding/start")
def onboarding_start(req: OnboardingRequest):
    """
    The actual 'day one' flow for a genuinely new user: no fictional seed
    data, decisions start at zero, isolated under their own phone number.
    Everything from here on comes from real ingestion (upload / Drive sync)
    against this person's own profile.
    """
    if not req.phone_number.strip() or not req.user_name.strip() or not req.long_term_goal.strip():
        raise HTTPException(400, "Phone number, name, and at least one long-term goal are required.")
    return start_fresh_profile(
        phone_number=req.phone_number.strip(),
        user_name=req.user_name,
        agent_name=req.agent_name,
        age=req.age,
        gender=req.gender,
        long_term_goal=req.long_term_goal,
    )


@app.post("/api/decide/stream")
def decide_stream(query: DecisionQuery):
    provider = get_provider()

    def event_gen():
        for step in run_pipeline(provider, query.phone_number, query.dilemma):
            yield f"data: {json.dumps(step)}\n\n"
            time.sleep(0.6)  # small pacing delay so the trace is visibly sequential in the demo
            if step.get("agent") == "final":
                # persist so the outcome feedback loop has something to close later
                save_recommendation(
                    query.phone_number, query.dilemma, step["output"], step.get("citations")
                )
        yield "event: done\ndata: {}\n\n"

    return StreamingResponse(event_gen(), media_type="text/event-stream")


@app.get("/api/recommendations/pending")
def recommendations_pending(phone_number: str = DEMO_PHONE_NUMBER):
    return {"pending": get_pending_recommendations(phone_number)}


@app.post("/api/recommendations/resolve")
def recommendations_resolve(req: ResolveOutcomeRequest):
    """
    Closes the outcome feedback loop: the person reports what they actually
    did and what happened, which becomes a new decision entry grounded in
    Chronicle's own track record -- not just their pre-Chronicle history.
    """
    if not req.what_you_did.strip() or not req.what_happened.strip():
        raise HTTPException(400, "What you did and what happened are both required.")
    try:
        added = resolve_recommendation(
            req.phone_number, req.recommendation_id, req.what_you_did,
            req.what_happened, req.satisfaction, req.reflection,
        )
    except ValueError:
        raise HTTPException(404, "No such recommendation")
    return {"added": added}


@app.post("/api/feedback/submit")
def feedback_submit(req: FeedbackRequest):
    """
    A general, always-available channel for telling Chronicle anything --
    not tied to a specific past recommendation the way the outcome loop is.
    Reuses the same extraction pipeline as document upload (free text is
    just a document with no filename), so it inherits the same dedupe-aware
    behavior: only genuinely new information becomes a new decision.
    """
    if not req.text.strip():
        raise HTTPException(400, "Feedback text is required.")
    entries = extract_decisions_from_document(
        filename="feedback.txt",
        data=req.text.encode("utf-8"),
        mime_type="text/plain",
        existing_decisions=get_persona_context(req.phone_number)["decisions"],
    )
    if not entries:
        return {"added": [], "message": "Noted — nothing new to add to your history from this."}
    added = add_decisions(req.phone_number, entries, source="feedback")
    return {"added": added}


app.mount("/", StaticFiles(directory="../frontend", html=True), name="frontend")
