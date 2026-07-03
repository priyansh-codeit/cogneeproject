import json
import re
from app.llm.client import ai
from app.llm.prompts import match_prompt


def score_candidate_against_query(query: str, name: str, summary: str, skills: list) -> dict:
    """Ask the LLM to score fit. Falls back to a clearly-labeled neutral score
    if the model call or parsing fails — never fakes a confident number."""
    prompt = match_prompt(query, name, summary, skills)
    try:
        raw = ai.generate(prompt)
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip())
        result = json.loads(cleaned)
        return {
            "match_score": max(0, min(100, int(result.get("match_score", 50)))),
            "reasoning": result.get("reasoning") or "AI scoring returned no reasoning.",
            "matched_nodes": result.get("matched_nodes") or [],
        }
    except Exception as e:
        print(f"Scoring failed: {e}")
        return {
            "match_score": None,
            "reasoning": "Automated scoring failed for this candidate.",
            "matched_nodes": [],
        }
