from db import USERS


def delete(id: int):
    return {"deleted": USERS.pop(id, None)}
