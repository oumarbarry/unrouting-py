"""A Django project in one file.

Run with: cd examples/django_app && uv run python manage.py runserver
"""

import sys
from pathlib import Path

from django.conf import settings
from django.core.management import execute_from_command_line

from unrouting.django import file_routes

settings.configure(DEBUG=True, SECRET_KEY="example", ROOT_URLCONF=__name__)

urlpatterns = file_routes(Path(__file__).parent / "routes")

if __name__ == "__main__":
    execute_from_command_line(sys.argv)
