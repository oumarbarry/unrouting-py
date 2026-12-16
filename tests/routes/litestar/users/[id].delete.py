import litestar


@litestar.delete(status_code=200)
async def delete(id: int) -> dict:
    return {"deleted": id}
