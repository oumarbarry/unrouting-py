from django.http import JsonResponse


def get(request):
    return JsonResponse({"users": ["ada", "linus"]})
