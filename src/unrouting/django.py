"""File-based routing for Django."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

from asgiref.sync import iscoroutinefunction
from django.urls import URLPattern, path
from django.views import View

from ._core import Route, check_call, converters, load_routes

__all__ = ["file_routes"]

_CONVERTERS = {str: "str", int: "int", uuid.UUID: "uuid"}
_CSRF_METHODS = ("post", "put", "patch", "delete")


def file_routes(
    directory: str | Path, *, trailing_slash: bool = False
) -> list[URLPattern]:
    """Return the ``urlpatterns`` for the files of *directory*.

    Use ``include()`` to add a prefix. Patterns are named after their path:
    ``users-id`` for ``users/[id].py``.
    """
    names: dict[str, Path] = {}
    patterns = []
    for route in load_routes(directory):
        file = next(iter(route.files.values()))
        if route.name in names:
            raise ValueError(
                f"{file}: the URL name {route.name!r} is already used by "
                f"{names[route.name]}, rename one of the files"
            )
        names[route.name] = file

        if any(param.name == "self" for param in route.params):
            raise ValueError(f"{file}: Django reserves the parameter name 'self'")
        check_call(route, "request")
        types = converters(route, _CONVERTERS)
        url = route.path(lambda p, types=types: f"<{types[p.name]}:{p.name}>")
        url = url.removeprefix("/")
        # A catch-all would otherwise only match URLs that end with a slash.
        if trailing_slash and url and not any(p.catchall for p in route.params):
            url += "/"
        patterns.append(path(url, _build_view(route), name=route.name))
    return patterns


def _build_view(route: Route) -> Callable[..., Any]:
    """Django maps a URL to a single view: dispatch on the method with a View."""
    is_async = _values(route, iscoroutinefunction)
    _check_uniform(route, is_async, "must all be sync or all be async")
    attributes: dict[str, Any] = {
        method: staticmethod(handler) for method, handler in route.handlers.items()
    }
    # View does not look at options() to tell whether it is async.
    attributes["view_is_async"] = all(is_async.values())
    view: Any = type("FileRoute", (View,), attributes).as_view()

    # Django reads what these decorators set on the view itself, before the
    # method is known, so every handler of the URL has to agree.
    for name, default, decorator, methods in (
        ("csrf_exempt", False, "@csrf_exempt", _CSRF_METHODS),
        ("login_required", True, "@login_not_required", None),
        ("_non_atomic_requests", set(), "@non_atomic_requests", None),
        ("should_append_slash", True, "@no_append_slash", None),
    ):
        values = _values(route, lambda fn, n=name, d=default: getattr(fn, n, d))
        if methods:
            values = {m: value for m, value in values.items() if m in methods}
        _check_uniform(route, values, f"must all use {decorator}, or none of them")
        for value in values.values():
            setattr(view, name, value)

    # Set by @login_required for LoginRequiredMiddleware. A public get() next to a
    # protected post() is fine: the decorator still does its own redirect.
    for name in ("login_url", "redirect_field_name"):
        values = _values(route, lambda fn, n=name: getattr(fn, n, None))
        first, *others = values.values()
        if first is not None and all(value == first for value in others):
            setattr(view, name, first)
    return view


def _values(route: Route, read: Callable[[Any], Any]) -> dict[str, Any]:
    return {method: read(handler) for method, handler in route.handlers.items()}


def _check_uniform(route: Route, values: dict[str, Any], rule: str) -> None:
    for method, value in values.items():
        first = next(iter(values))
        if value != values[first]:
            raise ValueError(
                f"{route.files[method]}: {method}() and {first}() share a URL and "
                f"{rule} (see {route.files[first]})"
            )
