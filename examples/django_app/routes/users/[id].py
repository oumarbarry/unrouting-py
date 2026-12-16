from db import USERS
from django.http import Http404, JsonResponse


def get(request, id: int):
    if id not in USERS:
        raise Http404("user not found")
    return JsonResponse({"id": id, "name": USERS[id]})
