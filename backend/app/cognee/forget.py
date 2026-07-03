from app.cognee.client import get_cognee

async def delete_all_candidates():
    """
    Delete every stored candidate.
    """
    await get_cognee().forget(everything=True)
