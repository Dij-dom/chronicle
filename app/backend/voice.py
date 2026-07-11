"""
Transcribes recorded audio via Gemini's multimodal audio understanding (the
"Gemini Audio" capability named in the hackathon stack) -- not a browser-
native speech API. This is a batch record-then-transcribe flow rather than
full Gemini Flash Live (a real-time streaming API with interruption
handling), which is out of scope given the time budget, but it's still
genuine Gemini usage for voice capture, not a browser trick standing in
for it.
"""

import os


def transcribe_audio(data: bytes, mime_type: str) -> str:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    response = client.models.generate_content(
        model="gemini-3.5-flash",
        contents=[
            types.Part.from_bytes(data=data, mime_type=mime_type),
            "Transcribe this audio verbatim. Return only the spoken words, no commentary, no timestamps, no quotes around it.",
        ],
    )
    return response.text.strip()
