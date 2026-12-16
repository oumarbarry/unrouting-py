from pathlib import Path

import pytest
from django.test import override_settings
from django.urls import include, path, reverse

from conftest import django_client, serve, write
from unrouting.django import file_routes

ROUTES = Path(__file__).parent / "routes" / "django"
JSON = "from django.http import JsonResponse\n"
EXEMPT = "from django.views.decorators.csrf import csrf_exempt\n"


def view(method: str, args: str = "request", decorator: str = "") -> str:
    body = f"def {method}({args}): return JsonResponse({{'ok': '{method}'}})\n"
    return (f"@{decorator}\n" if decorator else "") + body


def test_include_and_reverse():
    urls = (path("api/", include(file_routes(ROUTES))),)
    assert django_client(urls)("GET", "/api/users/42") == (200, {"user": 42})
    with override_settings(ROOT_URLCONF=urls):
        assert reverse("index") == "/api/"
        assert reverse("users-id", kwargs={"id": 3}) == "/api/users/3"


def test_trailing_slash(tmp_path):
    files = {
        "index.py": JSON + view("get"),
        "users.py": JSON + view("get"),
        "files/[...path].py": JSON
        + "def get(request, path): return JsonResponse({'path': path})\n",
    }
    call = django_client(file_routes(write(tmp_path, files), trailing_slash=True))
    assert call("GET", "/")[0] == 200
    assert call("GET", "/users/")[0] == 200
    assert call("GET", "/users")[0] == 301
    assert call("GET", "/files/a/b") == (200, {"path": "a/b"})


def test_head_options_and_native_differences(tmp_path):
    write(
        tmp_path,
        {
            "users/me.py": JSON + view("get"),
            "users/[id].delete.py": JSON + view("delete", "request, id: str"),
            "posts/[id].py": JSON + view("get", "request, id: int"),
            "custom.py": JSON + view("options"),
        },
    )
    call = serve("django", tmp_path)
    assert call("HEAD", "/users/me")[0] == 200
    assert call("OPTIONS", "/users/me")[0] == 200
    assert call("DELETE", "/users/me")[0] == 405
    assert call("GET", "/posts/abc")[0] == 404
    assert call("GET", "/users/me/")[0] == 404
    assert call("OPTIONS", "/custom") == (200, {"ok": "options"})


def test_class_based_view_and_mixed_segment(tmp_path):
    source = (
        JSON + "from django.views import View\n"
        "class Report(View):\n"
        "    def get(self, request, year): return JsonResponse({'year': year})\n"
        "get = Report.as_view()\n"
    )
    write(tmp_path, {"report-[year].py": source})
    assert serve("django", tmp_path)("GET", "/report-2026") == (200, {"year": "2026"})


def test_async_routes(tmp_path):
    source = JSON + "async " + view("get") + "async " + view("post")
    write(tmp_path, {"a.py": source})
    call = serve("django", tmp_path)
    assert call("GET", "/a") == (200, {"ok": "get"})
    assert call("OPTIONS", "/a")[0] == 200


def csrf_client(root: Path):
    return django_client(file_routes(root), enforce_csrf_checks=True)


def test_csrf_is_enforced_by_default(tmp_path):
    write(tmp_path, {"a.py": JSON + view("get") + view("post")})
    call = csrf_client(tmp_path)
    assert call("GET", "/a")[0] == 200
    assert call("POST", "/a")[0] == 403


def test_csrf_exempt_handlers(tmp_path):
    write(
        tmp_path,
        {
            "a.get.py": JSON + view("get"),
            "a.post.py": JSON + EXEMPT + view("post", decorator="csrf_exempt"),
            "a.put.py": JSON + EXEMPT + view("put", decorator="csrf_exempt"),
        },
    )
    call = csrf_client(tmp_path)
    assert call("POST", "/a") == (200, {"ok": "post"})
    assert call("PUT", "/a") == (200, {"ok": "put"})


def test_csrf_exempt_get_does_not_exempt_the_url(tmp_path):
    source = JSON + EXEMPT + view("get", decorator="csrf_exempt") + view("post")
    write(tmp_path, {"a.py": source})
    assert csrf_client(tmp_path)("POST", "/a")[0] == 403


LOGIN = "from django.contrib.auth.decorators import login_not_required\n"
ATOMIC = "from django.db.transaction import non_atomic_requests\n"


@pytest.mark.parametrize(
    ("source", "attribute", "expected"),
    [
        (LOGIN + view("get", decorator="login_not_required"), "login_required", False),
        (view("get"), "login_required", True),
        (
            ATOMIC + view("get", decorator="non_atomic_requests"),
            "_non_atomic_requests",
            {"default"},
        ),
    ],
)
def test_view_attributes_are_kept(tmp_path, source, attribute, expected):
    write(tmp_path, {"a.py": JSON + source})
    [pattern] = file_routes(tmp_path)
    assert getattr(pattern.callback, attribute) == expected


@pytest.mark.parametrize(
    ("source", "message"),
    [
        (EXEMPT + view("put", decorator="csrf_exempt") + view("post"), "csrf_exempt"),
        (LOGIN + view("get", decorator="login_not_required") + view("post"), "login"),
        (
            ATOMIC + view("get", decorator="non_atomic_requests") + view("post"),
            "atomic",
        ),
        ("async " + view("get") + view("post"), "async"),
        ("async " + view("get") + view("options"), "async"),
        ("def get(): ...\n", "does not match its URL"),
        (view("get", "request, extra"), "does not match its URL.*extra"),
    ],
)
def test_startup_errors(tmp_path, source, message):
    write(tmp_path, {"a.py": JSON + source})
    with pytest.raises(ValueError, match=message) as error:
        file_routes(tmp_path)
    assert str(error.value).startswith(str(tmp_path.resolve() / "a.py"))


def test_two_routes_with_the_same_name(tmp_path):
    source = JSON + view("get", "request, id=None")
    write(tmp_path, {"users/id.py": source, "users/[id].py": source})
    with pytest.raises(ValueError, match=r"users-id.*users/id\.py"):
        file_routes(tmp_path)


def test_unsupported_parameter_type(tmp_path):
    write(tmp_path, {"[x].py": JSON + view("get", "request, x: float")})
    with pytest.raises(ValueError, match=r"float.*expected one of: str, int, UUID"):
        file_routes(tmp_path)


def test_class_based_view_parameter_type(tmp_path):
    source = (
        JSON + "from django.views import View\n"
        "class User(View):\n"
        "    def get(self, request, id: int): return JsonResponse({'id': id})\n"
        "get = User.as_view()\n"
    )
    write(tmp_path, {"[id].py": source})
    assert serve("django", tmp_path)("GET", "/3") == (200, {"id": 3})


def test_login_required_settings_are_kept(tmp_path):
    source = (
        JSON + "from django.contrib.auth.decorators import login_required\n"
        "login = login_required(login_url='/staff', redirect_field_name='back')\n"
    )
    write(
        tmp_path,
        {
            "a.py": source + view("get", decorator="login"),
            # Legitimate: a public page with a protected action.
            "b.py": source + view("get") + view("post", decorator="login"),
        },
    )
    a, b = (pattern.callback for pattern in file_routes(tmp_path))
    assert (a.login_url, a.redirect_field_name) == ("/staff", "back")
    assert not hasattr(b, "login_url")


def test_no_append_slash_is_kept(tmp_path):
    decorator = "from django.views.decorators.common import no_append_slash\n"
    source = JSON + decorator + view("get", decorator="no_append_slash")
    write(tmp_path, {"a.py": source})
    call = django_client(file_routes(tmp_path, trailing_slash=True))
    assert call("GET", "/a")[0] == 404


def test_only_async_options(tmp_path):
    write(tmp_path, {"a.py": JSON + "async " + view("options")})
    call = serve("django", tmp_path)
    assert call("OPTIONS", "/a") == (200, {"ok": "options"})
    assert call("GET", "/a")[0] == 405


def test_parameter_named_self(tmp_path):
    write(tmp_path, {"[self].py": JSON + view("get", "request, self")})
    with pytest.raises(ValueError, match="'self'"):
        file_routes(tmp_path)
