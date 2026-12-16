from db import USERS


async def delete(id: int):
    return {"deleted": USERS.pop(id, None)}
