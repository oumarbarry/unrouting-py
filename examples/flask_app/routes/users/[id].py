from db import USERS
from flask import abort


def get(id: int):
    if id not in USERS:
        abort(404)
    return {"id": id, "name": USERS[id]}
