# Chronicle

A decision-support assistant that answers a dilemma using **your own goals and decision history**, not generic advice.

Chronicle reads documents such as resumes and journal entries, turns them into a record of past decisions (what you chose, why, and how it turned out), and uses a team of agents to reason over that record. Recommendations cite the past decisions they rest on.

It began as a prototype for the Google DeepMind Bangalore Hackathon and is now a personal project. The current version focuses on career decisions.

> **Status: prototype.** It runs locally and is not safe to deploy publicly. See [Limitations](#limitations).

## How it works

```
resume / journal / Drive folder
            |
      Ingestion Agent  ->  decision history (PostgreSQL)
                                   |
dilemma  ->  Orchestrator  ->  Scout and Quant (only when needed)
                                   |
             Pattern -> Goal Alignment -> Devil's Advocate -> Synthesis
                                   |
                  recommendation with cited decisions
                                   |
                  you report what happened (new decision)
```

| Agent | Job |
|---|---|
| Orchestrator | Plans each run: whether to sync Drive first, and which agents to call |
| Ingestion | Extracts decisions from documents and skips ones already recorded |
| Scout | Researches a company, place or programme named in the dilemma |
| Quant | Does the arithmetic when the dilemma turns on real numbers |
| Pattern | Finds a recurring behaviour in your past decisions |
| Goal Alignment | Checks which option moves you towards your stated goals |
| Devil's Advocate | Argues against the emerging answer |
| Synthesis | Writes the final recommendation |

## Features

- Upload a document, or sync a Google Drive folder named `Chronicle` (read-only access)
- Ask by typing or by voice
- Watch each agent's output as it streams in
- Close the loop: record what you actually did, so it informs later advice
- A demo persona, Ananya Rao (fictional), with sample documents in `app/backend/demo_assets/`

## Tech stack

FastAPI, PostgreSQL, SQLAlchemy, Alembic, Google Gemini (`google-genai`), Google Drive API, and plain HTML, CSS and JavaScript with no build step.

## Running locally

You need Python 3.10 or newer, Docker, and a [Gemini API key](https://aistudio.google.com/apikey).

```bash
# 1. Start PostgreSQL (uses port 5432)
docker compose up -d postgres

# 2. Install dependencies
cd app/backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 3. Configure
cp .env.example .env      # then fill in your keys
source .env

# 4. Create the tables
alembic upgrade head

# 5. Run (from app/backend)
uvicorn main:app --port 8000 --reload
```

Open <http://localhost:8000/app.html> for the app, or <http://localhost:8000/> for the homepage. Enter `0000000000` to load the demo persona. Her history starts empty: upload the files in `demo_assets/` to build it.

If port 5432 is already taken, change the port mapping in `docker-compose.yml` and in `DATABASE_URL`.

### Configuration

| Variable | Needed for |
|---|---|
| `DATABASE_URL` | Required to start |
| `GEMINI_API_KEY` | Asking a dilemma, document extraction, voice, Scout |
| `LLM_PROVIDER` | `gemini` for real reasoning agents. The default, `mock`, returns canned text for them |
| `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET` | Google Drive sync (optional) |

Mock mode does not make the app work offline: the Orchestrator still calls Gemini.

For Drive sync, create a web OAuth client in Google Cloud with the redirect URI `http://localhost:8000/api/auth/google/callback`.

## Project layout

```
app/
  backend/
    main.py              API routes
    agents.py            Orchestrator and reasoning agents
    ingestion*.py        Document and Drive extraction
    scout_agent.py       External research
    llm_provider.py      Gemini and mock providers
    models.py, db.py     Database models and sessions
    store.py             Per-user data access
    migrations/          Alembic migrations
  frontend/              Homepage, app and explainer pages
docker-compose.yml       Local PostgreSQL
```

## Limitations

- **No real authentication.** Typing any phone number opens that profile.
- **Google OAuth tokens are stored unencrypted**, and CORS allows any origin.
- **Not private by design yet.** Documents and audio are sent to Gemini for processing.
- **The whole decision history goes into each prompt**, so cost and latency grow with use.
- **No automated tests.**

## Roadmap

- Phone OTP authentication
- Summarised memory instead of sending the full history
- On-device extraction, so raw documents and audio stay on the phone
- A mobile app

## License

[Apache 2.0](LICENSE)
