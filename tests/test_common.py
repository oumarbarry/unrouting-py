"""The same tree answers the same requests in every framework."""

from pathlib import Path

import pytest

from conftest import serve

ROUTES = Path(__file__).parent / "routes"
FRAMEWORKS = ["fastapi", "flask", "django", "litestar"]


@pytest.fixture(scope="module", params=FRAMEWORKS)
def call(request):
    return serve(request.param, ROUTES / request.param)


@pytest.mark.parametrize(
    ("method", "url", "expected"),
    [
        ("GET", "/", {"page": "home"}),
        ("GET", "/users", {"users": ["ada", "linus"]}),
        ("POST", "/users", {"created": True}),
        ("GET", "/users/me", {"user": "me"}),
        ("GET", "/users/42", {"user": 42}),
        ("DELETE", "/users/42", {"deleted": 42}),
        ("GET", "/users/42/posts/hello", {"user": 42, "post": "hello"}),
        ("GET", "/files/a/b/c.txt", {"path": "a/b/c.txt"}),
        ("GET", "/stats", {"stats": []}),
    ],
)
def test_responses(call, method, url, expected):
    assert call(method, url) == (200, expected)


@pytest.mark.parametrize(
    ("method", "url", "status"),
    [
        ("PUT", "/users", 405),
        ("POST", "/users/42", 405),
        ("GET", "/nope", 404),
        ("GET", "/admin/stats", 404),
        ("GET", "/_db", 404),
    ],
)
def test_errors(call, method, url, status):
    assert call(method, url)[0] == status
