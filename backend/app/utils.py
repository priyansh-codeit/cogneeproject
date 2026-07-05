import os
import json
import re
import fitz
import requests
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from dotenv import load_dotenv
from app.cognee.remember import remember_resume

load_dotenv()

COGNEE_API_KEY = os.getenv('COGNEE_API_KEY')
COGNEE_ENDPOINT = os.getenv('COGNEE_ENDPOINT')

BACKEND_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = Path(__file__).resolve().parents[2]
UPLOAD_DIR = str(ROOT_DIR / 'uploads')
DATA_DIR = BACKEND_DIR / 'data'
CANDIDATE_REGISTRY = DATA_DIR / 'candidates.json'

os.makedirs(UPLOAD_DIR, exist_ok=True)
DATA_DIR.mkdir(parents=True, exist_ok=True)


def extract_text_from_pdf(file_path: str) -> str:
    document = fitz.open(file_path)
    text = []
    for page in document:
        text.append(page.get_text())
    document.close()
    return '\n'.join(text)


def build_candidate_summary(text: str) -> str:
    return text[:1200].replace('\n', ' ')


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def load_registered_candidates() -> list[dict]:
    if not CANDIDATE_REGISTRY.exists():
        return []

    try:
        with CANDIDATE_REGISTRY.open('r', encoding='utf-8') as file:
            data = json.load(file)
    except (json.JSONDecodeError, OSError):
        return []

    if not isinstance(data, list):
        return []

    return [candidate for candidate in data if isinstance(candidate, dict)]


def register_candidate(candidate: dict) -> None:
    candidates = load_registered_candidates()
    candidates = [item for item in candidates if item.get('id') != candidate.get('id')]
    candidates.append(candidate)

    temp_path = CANDIDATE_REGISTRY.with_suffix('.tmp')
    with temp_path.open('w', encoding='utf-8') as file:
        json.dump(candidates, file, indent=2)

    temp_path.replace(CANDIDATE_REGISTRY)


def _send_candidate_to_cognee(url: str, payload: dict, headers: dict) -> bool:
    try:
        response = requests.post(url, json=payload, headers=headers, timeout=15)
        response.raise_for_status()
        return True
    except requests.RequestException:
        return False


async def store_candidate_memory(candidate: dict, resume_text: str) -> bool:
    try:
        await remember_resume(
            candidate_id=candidate["id"],
            resume_text=resume_text,
            source_filename=candidate.get("source_filename"),
        )
        return True
    except Exception as e:
        print(f"Cognee error: {e}")
        return False


async def parse_resume_with_ai(resume_text: str) -> Optional[dict]:
    """
    Uses the Gemini-based parser (app/llm) to extract structured candidate
    fields from raw resume text. Returns None if AI parsing isn't available
    or fails, so the caller can fall back to the basic behavior.
    """
    try:
        from app.llm.client import ai
        from app.llm.prompts import resume_prompt
    except Exception as e:
        print(f"AI parser unavailable: {e}")
        return None

    try:
        raw_response = await ai.generate_async(resume_prompt(resume_text))
    except Exception as e:
        print(f"AI parsing failed: {e}")
        return None

    # Gemini wraps JSON in ```json ... ``` fences — strip them before parsing.
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw_response.strip())

    try:
        return json.loads(cleaned)
    except json.JSONDecodeError as e:
        print(f"AI response was not valid JSON: {e}")
        return None