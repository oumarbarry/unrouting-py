import litestar
from db import USERS
from litestar.params import FromPath


@litestar.delete(status_code=200)
async def delete(id: FromPath[int]) -> dict:
    return {"deleted": USERS.pop(id, None)}
