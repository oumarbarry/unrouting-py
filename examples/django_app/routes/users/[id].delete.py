from db import USERS
from django.http import JsonResponse


def delete(request, id: int):
    return JsonResponse({"deleted": USERS.pop(id, None)})
