import os
import asyncio
import time
from pathlib import Path

from dotenv import load_dotenv

# Load backend/.env
env_path = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(dotenv_path=env_path)

API_KEY = os.getenv("GEMINI_API_KEY")
MODEL = os.getenv("GEMINI_MODEL", "gemini-1.5-flash")


class AIClient:
    """Lazy-initialised Gemini wrapper.

    The google-genai client is only created on the first actual call,
    so importing this module never raises — even when GEMINI_API_KEY
    is missing or not yet set.  Missing-key errors surface at call time
    and are caught by callers.
    """

    def __init__(self):
        self._client = None

    def _get_client(self):
        if self._client is None:
            if not API_KEY:
                raise ValueError("GEMINI_API_KEY not found in environment.")
            if not MODEL:
                raise ValueError("GEMINI_MODEL not found in environment.")
            from google import genai as _genai
            self._client = _genai.Client(api_key=API_KEY)
        return self._client

    def generate(self, prompt: str) -> str:
        """Blocking Gemini call with one retry on transient errors."""
        client = self._get_client()
        for attempt in range(2):
            try:
                response = client.models.generate_content(
                    model=MODEL,
                    contents=prompt,
                )
                return response.text
            except Exception as e:
                print(f"Attempt {attempt + 1} failed: {e}")
                if attempt == 1:
                    raise
                time.sleep(3)

    async def generate_async(self, prompt: str) -> str:
        """Non-blocking wrapper — runs the blocking call in a thread pool
        so FastAPI's event loop is never stalled."""
        return await asyncio.to_thread(self.generate, prompt)


ai = AIClient()