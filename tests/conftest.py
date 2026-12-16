from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

Call = Callable[..., "tuple[int, Any]"]


def fastapi_client(app) -> Call:
    from fastapi.testclient import TestClient

    client = TestClient(app)

    def call(method: str, url: str):
        response = client.request(method, url)
        ok = response.is_success and response.content
        return response.status_code, response.json() if ok else None

    return call


def flask_client(app) -> Call:
    client = app.test_client()

    def call(method: str, url: str):
        response = client.open(url, method=method)
        ok = response.is_json and response.data
        return response.status_code, response.json if ok else None

    return call


def django_client(urlpatterns, **client_options: Any) -> Call:
    from django.test import Client, override_settings

    client = Client(**client_options)

    def call(method: str, url: str):
        with override_settings(ROOT_URLCONF=tuple(urlpatterns)):
            response = client.generic(method, url)
        ok = response.status_code == 200 and response.content
        return response.status_code, response.json() if ok else None

    return call


def litestar_client(app) -> Call:
    from litestar.testing import TestClient

    client = TestClient(app)

    def call(method: str, url: str):
        response = client.request(method, url)
        ok = response.is_success and response.content
        return response.status_code, response.json() if ok else None

    return call


def serve(framework: str, directory: Path) -> Call:
    """Build an app of *framework* from *directory* and return a tiny client."""
    if framework == "fastapi":
        from fastapi import FastAPI

        from unrouting.fastapi import add_file_routes

        app = FastAPI()
        add_file_routes(app, directory)
        return fastapi_client(app)
    if framework == "flask":
        from flask import Flask

        from unrouting.flask import add_file_routes

        app = Flask(__name__)
        add_file_routes(app, directory)
        return flask_client(app)
    if framework == "django":
        from unrouting.django import file_routes

        return django_client(file_routes(directory))
    from litestar import Litestar

    from unrouting.litestar import add_file_routes

    app = Litestar()
    add_file_routes(app, directory)
    return litestar_client(app)


def write(root: Path, files: dict[str, str]) -> Path:
    for name, source in files.items():
        file = root / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(source)
    return root


@pytest.fixture(scope="session", autouse=True)
def django_settings():
    import django
    from django.conf import settings

    settings.configure(
        ALLOWED_HOSTS=["*"],
        SECRET_KEY="tests",
        MIDDLEWARE=[
            "django.middleware.common.CommonMiddleware",
            "django.middleware.csrf.CsrfViewMiddleware",
        ],
    )
    django.setup()
