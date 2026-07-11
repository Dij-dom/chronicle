import json
import time

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from agents import run_pipeline
from llm_provider import get_provider
from seed_data import get_persona_context

app = FastAPI(title="Chronicle - Career Decisions")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class DecisionQuery(BaseModel):
    dilemma: str


@app.get("/api/persona")
def persona():
    return get_persona_context()


@app.post("/api/decide/stream")
def decide_stream(query: DecisionQuery):
    provider = get_provider()

    def event_gen():
        for step in run_pipeline(provider, query.dilemma):
            yield f"data: {json.dumps(step)}\n\n"
            time.sleep(0.6)  # small pacing delay so the trace is visibly sequential in the demo
        yield "event: done\ndata: {}\n\n"

    return StreamingResponse(event_gen(), media_type="text/event-stream")


app.mount("/", StaticFiles(directory="../frontend", html=True), name="frontend")
