from django.http import JsonResponse


def get(request, id: int):
    return JsonResponse({"user": id})
