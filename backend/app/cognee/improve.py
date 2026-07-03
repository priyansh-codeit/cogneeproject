from app.cognee.client import get_cognee

async def improve_memory():
    """
    Improve Cognee's memory after recruiter interactions.
    """
    await get_cognee().improve()
