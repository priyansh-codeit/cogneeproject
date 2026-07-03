# RecruitAIr

> AI-powered recruiter workspace for memory-first hiring.

---

## RecruitAI – Memory-First Hiring OS

**RecruitAIr** is a premium recruiter assistant built to turn resumes, interview notes, and hiring history into a searchable memory layer.

- **Candidate intelligence** that learns from every resume, note, and interview update.
- **AI memory evidence** surfaced as recruiter decision support.
- **Modern SaaS dashboard** with recruiter workflows, candidate scoring, and persistent candidate history.

---

## ✨ What it does

- Upload resumes and CVs for automated parsing
- Capture candidate context as persistent memory
- Surface candidate rankings with transparent reasoning
- Track hiring feedback and candidate status changes
- Search candidates using recruiter-friendly language

---

## 🧠 Core experience

- **Memory-first candidate workspace**
- **Persistent interview timeline**
- **AI recruiter assistant chat**
- **Candidate recommendation traceability**
- **Dashboard-first recruiter workflow**

---

## 🛠️ Tech Stack

| Layer | Tools |
| --- | --- |
| Frontend | React, Vite, Tailwind-style CSS |
| Backend | FastAPI, Python |
| AI | Gemini / Inference API |
| Memory | Cognee |
| Resume Processing | PyMuPDF |

---

## 📁 Project structure

```txt
recruitAIr/
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py
│   │   ├── schemas.py
│   │   └── utils.py
│   ├── requirements.txt
├── frontend/
│   ├── index.html
│   ├── package.json
│   ├── vite.config.js
│   ├── src/
│   │   ├── main.jsx
│   │   ├── App.jsx
│   │   └── style.css
├── README.md
```

---

## 🚀 Quick start

### 1. Backend setup

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate   # Windows
pip install -r requirements.txt
```

### 2. Configure backend

Copy `backend/.env.example` to `backend/.env` and fill in your keys.

### 3. Start the backend

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 4. Start the frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` to view the RecruitAIr dashboard.

---

## 📌 Notes

- This repo is frontend-first and designed for recruiter workflows.
- Resume upload and memory graph features are exposed through the dashboard UI.
- Keep backend changes separate from frontend work.

---

## 🌐 Deployment

GitHub Pages only hosts the **static frontend** bundle. The FastAPI backend must be deployed separately on a platform like [Render](https://render.com), [Railway](https://railway.app), or [Fly.io](https://fly.io).

Once the backend is live:

1. Copy its public URL (no trailing slash, e.g. `https://recruitair-api.onrender.com`).
2. Go to your GitHub repo → **Settings → Secrets and variables → Actions**.
3. Add a secret named **`BACKEND_URL`** with that URL as the value.

The `deploy.yml` workflow injects this secret as `VITE_BACKEND_URL` at build time so the deployed frontend points at your real backend instead of `localhost`.

> **Local dev:** copy `frontend/.env.example` to `frontend/.env` and set `VITE_BACKEND_URL=http://127.0.0.1:8000`.

---

## 💬 Contributors

Built by **Priyansh**, **Aayan**, **Ranak**, and **Harshit** — focused on clean recruiter UX, memory-driven AI, and fast hiring workflows.
