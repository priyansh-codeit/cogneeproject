# RecruitAIr

> A memory-first AI recruiter assistant — resumes go in, structured candidates and explainable rankings come out.


---

## What it does

RecruitAIr turns a pile of resumes into a searchable, explainable candidate memory:

- **Upload** a resume (PDF) → Gemini extracts structured fields (name, email, skills, education, experience) automatically.
- **Search** in plain language (`"backend engineer with startup experience"`) → candidates are individually scored against the query by an LLM, with a plain-English reason for each score — not keyword matching.
- **Chat** with an assistant that can summarize a candidate, explain a match, or answer questions using both the parsed resume data and Cognee's recalled memory.
- **Feedback** (shortlist / reject / interview) is recorded per recruiter and stored in memory via [Cognee](https://www.cognee.ai/), so the system accumulates hiring context over time instead of treating every search as a blank slate.

Built for the Cognee Hackathon — the goal isn't "an app that uses an LLM," it's a workspace that **remembers** how a recruiter hires.

---

## Tech stack

| Layer | Tools |
|---|---|
| Frontend | React + Vite |
| Backend | FastAPI (Python) |
| Resume parsing | PyMuPDF (text extraction) + Gemini (structured extraction) |
| Candidate scoring | Gemini, scored per-candidate in parallel |
| Memory | [Cognee](https://www.cognee.ai/) (remember / recall / forget / improve) |
| Frontend hosting | GitHub Pages |
| Backend hosting | Render (or any host that can run a long-lived Python process) |

---

## Project structure

```
recruitAIr/
├── backend/
│   ├── app/
│   │   ├── main.py          # all API routes
│   │   ├── schemas.py       # Pydantic request/response models
│   │   ├── utils.py         # PDF extraction, AI parsing, candidate persistence
│   │   ├── cognee/          # remember / recall / forget / improve / interaction
│   │   └── llm/             # Gemini client, prompts, candidate scoring
│   ├── data/                # candidates.json — local candidate registry (runtime data)
│   └── requirements.txt
├── frontend/
│   └── src/App.jsx          # single-page dashboard: upload, search, chat, feedback
└── .github/workflows/deploy.yml   # builds & deploys frontend to GitHub Pages
```

---

## Running it locally

### 1. Backend

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # macOS/Linux

pip install -r requirements.txt
cp .env.example .env          # then fill in the values below
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000/docs` to explore and test every endpoint directly.

**Required environment variables** (`backend/.env`):

```
GEMINI_API_KEY=                          # get one free at https://aistudio.google.com/apikey
GEMINI_MODEL=gemini-2.5-flash
LLM_PROVIDER=gemini
LLM_MODEL=gemini/gemini-2.5-flash
EMBEDDING_PROVIDER=gemini
EMBEDDING_MODEL=gemini/gemini-embedding-001
EMBEDDING_DIMENSIONS=3072
ENABLE_BACKEND_ACCESS_CONTROL=false
COGNEE_API_KEY=                          # optional, leave blank if unused
COGNEE_ENDPOINT=https://api.cognee.ai
TEMPERATURE=0.2
```

Don't set `HOST` / `PORT` here — they aren't read by the app; the run command controls binding.

### 2. Frontend

```bash
cd frontend
npm install
cp .env.example .env          # set VITE_BACKEND_URL=http://127.0.0.1:8000
npm run dev
```

Open `http://localhost:5173`.

---

## API reference

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/upload` | Upload a resume PDF → parsed + stored candidate |
| `POST` | `/search` | Natural-language query → candidates ranked with score + reasoning |
| `GET` | `/candidates` | List all registered candidates |
| `POST` | `/chat` | Conversational Q&A over candidates + Cognee memory |
| `POST` | `/feedback` | Record a recruiter action (shortlisted / rejected / interviewed / etc.) |
| `POST` | `/improve` | Trigger Cognee memory self-improvement |
| `POST` | `/forget` | Clear all stored Cognee memory |

Full interactive docs at `/docs` on any running instance.

**Note:** `/chat` returns free-text prose (not a structured ranked list) — for ranking candidates against requirements, use `/search`, which scores each candidate individually and returns structured, sorted results.

---

## Deployment

GitHub Pages only serves the **static frontend**. The FastAPI backend needs a host that can run a persistent Python process — [Render](https://render.com)'s free tier works well.

**Backend (Render):**
- Root Directory: `backend`
- Build Command: `pip install -r requirements.txt`
- Start Command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- Add all the environment variables listed above in the Render dashboard

> Render's free tier spins down after 15 minutes of inactivity — the first request after a gap can take 30–60 seconds to wake it back up. Hit `/docs` a few minutes before a live demo to warm it up.

**Frontend (GitHub Pages):**
1. Deploy the backend first and copy its public URL.
2. In this repo → **Settings → Secrets and variables → Actions**, add a secret named `BACKEND_URL` with that URL.
3. Push to `main` (or re-run the workflow manually) — `deploy.yml` injects it as `VITE_BACKEND_URL` at build time.

---

## Known limitations

- **`backend/data/candidates.json`** is the local candidate registry. On free-tier hosts without persistent disks (Render free tier included), this resets whenever the service restarts — candidates don't survive a redeploy.
- **`/chat` sends the entire candidate registry as context on every message** — fine for a hackathon-scale demo, but doesn't scale to large candidate lists without filtering/summarizing first.
- Gemini's output shape isn't perfectly consistent between calls (e.g. `education` sometimes comes back as strings, sometimes as objects) — the backend normalizes this defensively, but treat AI-parsed fields as best-effort, not guaranteed-schema.

---

## Contributors

Built by **Priyansh**, **Aayan**, **Ranak**, and **Harshit** for the Cognee Hackathon.
