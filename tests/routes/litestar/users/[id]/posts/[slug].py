async def get(id: int, slug: str) -> dict:
    return {"user": id, "post": slug}
