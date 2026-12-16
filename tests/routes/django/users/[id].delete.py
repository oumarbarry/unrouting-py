from django.http import JsonResponse


def delete(request, id: int):
    return JsonResponse({"deleted": id})
