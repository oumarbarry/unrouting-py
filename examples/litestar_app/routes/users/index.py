from db import USERS


async def get() -> dict[int, str]:
    return USERS
