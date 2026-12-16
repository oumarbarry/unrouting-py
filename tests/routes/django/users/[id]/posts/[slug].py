from django.http import JsonResponse


def get(request, id: int, slug: str):
    return JsonResponse({"user": id, "post": slug})
