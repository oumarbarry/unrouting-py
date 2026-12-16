from db import USERS
from litestar.exceptions import NotFoundException
from litestar.params import FromPath


async def get(id: FromPath[int]) -> dict:
    if id not in USERS:
        raise NotFoundException("user not found")
    return {"id": id, "name": USERS[id]}
