import os
import asyncio
import time
from pathlib import Path
import requests

from dotenv import load_dotenv

# Load backend/.env
env_path = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(dotenv_path=env_path)

LLM_PROVIDER = os.getenv("LLM_PROVIDER", "").lower()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-1.5-flash")

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
OPENAI_API_BASE = os.getenv("OPENAI_API_BASE", "https://api.openai.com/v1")


class AIClient:
    """Lazy-initialised multi-provider LLM wrapper.

    Supports:
    1. Gemini (using google-genai SDK)
    2. OpenAI or OpenAI-compatible custom endpoints (like OpenRouter, Groq, Together, DeepSeek, local Ollama)
    """

    def __init__(self):
        self._provider = None
        self._gemini_client = None

    def _determine_provider(self):
        if self._provider is not None:
            return

        # Auto-detect provider if not explicitly set
        if LLM_PROVIDER in ("openai", "openrouter") or (OPENAI_API_KEY and not GEMINI_API_KEY):
            self._provider = "openai"
        else:
            self._provider = "gemini"

    def _get_gemini_client(self):
        if self._gemini_client is None:
            if not GEMINI_API_KEY:
                raise ValueError("GEMINI_API_KEY not found in environment.")
            from google import genai as _genai
            self._gemini_client = _genai.Client(api_key=GEMINI_API_KEY)
        return self._gemini_client

    def generate(self, prompt: str) -> str:
        """Synchronous generation with retries."""
        self._determine_provider()

        if self._provider == "gemini":
            client = self._get_gemini_client()
            for attempt in range(2):
                try:
                    response = client.models.generate_content(
                        model=GEMINI_MODEL,
                        contents=prompt,
                    )
                    return response.text
                except Exception as e:
                    print(f"Gemini attempt {attempt + 1} failed: {e}")
                    if attempt == 1:
                        raise
                    time.sleep(3)
        else:
            # OpenAI / OpenAI-compatible provider (using requests directly to avoid dependency updates)
            if not OPENAI_API_KEY:
                raise ValueError("OPENAI_API_KEY not found in environment.")

            url = f"{OPENAI_API_BASE.rstrip('/')}/chat/completions"
            headers = {
                "Authorization": f"Bearer {OPENAI_API_KEY}",
                "Content-Type": "application/json"
            }
            
            # Special header for OpenRouter if needed
            if "openrouter.ai" in url:
                headers["HTTP-Referer"] = "https://github.com/priyansh-codeit/recruitAIr"
                headers["X-Title"] = "RecruitAIr"

            payload = {
                "model": OPENAI_MODEL,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.2
            }

            for attempt in range(2):
                try:
                    response = requests.post(url, json=payload, headers=headers, timeout=30)
                    response.raise_for_status()
                    data = response.json()
                    return data["choices"][0]["message"]["content"]
                except Exception as e:
                    print(f"OpenAI/OpenRouter attempt {attempt + 1} failed: {e}")
                    if attempt == 1:
                        raise
                    time.sleep(3)

    async def generate_async(self, prompt: str) -> str:
        """Non-blocking generator wrapper."""
        return await asyncio.to_thread(self.generate, prompt)


ai = AIClient()