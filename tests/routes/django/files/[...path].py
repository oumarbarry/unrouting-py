from django.http import JsonResponse


def get(request, path: str):
    return JsonResponse({"path": path})
