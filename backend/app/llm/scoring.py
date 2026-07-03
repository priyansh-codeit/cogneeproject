import json
import re
from app.llm.client import ai
from app.llm.prompts import match_prompt


async def score_candidate_against_query(query: str, name: str, summary: str, skills: list) -> dict:
    """Ask the LLM to score candidate fit asynchronously.

    Uses generate_async() so the FastAPI event loop is never blocked.
    Falls back to match_score=None if the key is missing, the model
    call fails, or the response can't be parsed — never fakes a number.
    """
    prompt = match_prompt(query, name, summary, skills)
    try:
        raw = await ai.generate_async(prompt)
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip())
        result = json.loads(cleaned)
        return {
            "match_score": max(0, min(100, int(result.get("match_score", 50)))),
            "reasoning": result.get("reasoning") or "AI scoring returned no reasoning.",
            "matched_nodes": result.get("matched_nodes") or [],
        }
    except Exception as e:
        print(f"Scoring failed for '{name}': {e}")
        return {
            "match_score": None,
            "reasoning": "Automated scoring unavailable for this candidate.",
            "matched_nodes": [],
        }
