from django.http import JsonResponse


async def get(request):
    return JsonResponse({"user": "me"})
