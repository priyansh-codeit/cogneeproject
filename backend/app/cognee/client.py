import os
from pathlib import Path
from dotenv import load_dotenv


ENV_PATH = Path(__file__).resolve().parents[2] / ".env"


def set_if_empty(key: str, value: str):
    if not os.getenv(key):
        os.environ[key] = value


def configure_cognee_environment():
    load_dotenv(dotenv_path=ENV_PATH)

    gemini_api_key = os.getenv("GEMINI_API_KEY")
    gemini_model = os.getenv("GEMINI_MODEL") or "gemini-2.5-flash"

    if gemini_api_key:
        set_if_empty("LLM_PROVIDER", "gemini")
        set_if_empty("LLM_MODEL", f"gemini/{gemini_model}")
        set_if_empty("LLM_API_KEY", gemini_api_key)
        set_if_empty("EMBEDDING_PROVIDER", "gemini")
        set_if_empty("EMBEDDING_MODEL", "gemini/gemini-embedding-001")
        set_if_empty("EMBEDDING_API_KEY", gemini_api_key)
        set_if_empty("EMBEDDING_DIMENSIONS", "3072")

    set_if_empty("ENABLE_BACKEND_ACCESS_CONTROL", "false")


def get_cognee():
    configure_cognee_environment()

    try:
        import cognee
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "Cognee is not installed. Install/configure cognee to enable memory features."
        ) from exc

    return cognee
