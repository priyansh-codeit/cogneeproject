from typing import Optional
from app.cognee.client import get_cognee


async def remember_resume(candidate_id: str, resume_text: str, source_filename: Optional[str] = None):
    """
    Store candidate resume in Cognee.
    Candidate ID is embedded so it can be retrieved later.
    """

    memory = f"""
    CANDIDATE_ID: {candidate_id}
    SOURCE_FILENAME: {source_filename or "unknown"}

    {resume_text}
    """

    await get_cognee().remember(memory)
