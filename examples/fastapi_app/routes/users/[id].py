from db import USERS
from fastapi import HTTPException


async def get(id: int):
    if id not in USERS:
        raise HTTPException(404, "user not found")
    return {"id": id, "name": USERS[id]}
