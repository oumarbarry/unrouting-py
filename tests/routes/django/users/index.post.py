from django.http import JsonResponse


def post(request):
    return JsonResponse({"created": True})
