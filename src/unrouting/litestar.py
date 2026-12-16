"""File-based routing for Litestar."""

from __future__ import annotations

import datetime
import decimal
import inspect
import uuid
from pathlib import Path
from typing import Any

import litestar
from litestar import Litestar, Router
from litestar.exceptions import ImproperlyConfiguredException
from litestar.handlers import HTTPRouteHandler

from ._core import Param, Route, converters, load_routes

__all__ = ["add_file_routes"]

_CONVERTERS = {
    str: "str",
    int: "int",
    float: "float",
    uuid.UUID: "uuid",
    decimal.Decimal: "decimal",
    datetime.date: "date",
    datetime.datetime: "datetime",
    datetime.time: "time",
    datetime.timedelta: "timedelta",
}


def add_file_routes(app: Litestar | Router, directory: str | Path) -> None:
    """Register the files of *directory* as routes on *app*.

    Pass a ``Router`` to set a prefix, guards or dependencies. Handlers are
    plain functions, or functions decorated without a path when they need
    options: ``@litestar.delete(status_code=200)``.
    """
    routes = load_routes(directory)
    _check_paths(routes)
    routers = []
    for route in routes:
        types = converters(route, _CONVERTERS, (str, Path), _unwrap)
        path = route.path(lambda p, types=types: f"{{{p.name}:{types[p.name]}}}")
        handlers = [
            _build_handler(method, handler, route.files[method])
            # Litestar adds its own OPTIONS handler unless ours is registered first.
            for method, handler in sorted(
                route.handlers.items(), key=lambda item: item[0] != "options"
            )
        ]
        routers.append((route, Router(path=path, route_handlers=handlers)))
    for route, router in routers:
        try:
            app.register(router)
        except ImproperlyConfiguredException as error:
            files = ", ".join(dict.fromkeys(map(str, route.files.values())))
            raise ValueError(f"{files}: {error.detail}") from error


def _unwrap(handler: Any) -> Any:
    return handler.fn if isinstance(handler, HTTPRouteHandler) else handler


def _build_handler(method: str, handler: Any, file: Path) -> HTTPRouteHandler:
    if isinstance(handler, HTTPRouteHandler):
        if handler.paths != {"/"}:
            raise ValueError(
                f"{file}: {method}() has a path in its decorator, remove the path: "
                f"it comes from the file name"
            )
        if handler.http_methods != {method.upper()}:
            raise ValueError(
                f"{file}: {method}() is decorated for "
                f"{', '.join(sorted(handler.http_methods))}"
            )
        return handler
    # Litestar asks to choose for sync functions: a thread never blocks the loop.
    threaded = None if inspect.iscoroutinefunction(handler) else True
    if method == "options":
        return litestar.route(http_method="OPTIONS", sync_to_thread=threaded)(handler)
    return getattr(litestar, method)(sync_to_thread=threaded)(handler)


def _check_paths(routes: list[Route]) -> None:
    """Refuse the paths that Litestar accepts but then routes to the wrong place."""
    for route in routes:
        file = next(iter(route.files.values()))
        if any(len(segment) > 1 for segment in route.segments):
            raise ValueError(
                f"{file}: Litestar does not support text and parameters in the "
                f"same segment"
            )
        if not any(param.catchall for param in route.params):
            continue
        # In a given folder, Litestar sends everything to the catch-all.
        depth = len(route.segments) - 1
        for other in routes:
            if (
                other is not route
                and len(other.segments) > depth
                and isinstance(other.segments[depth][0], Param)
                and _shape(other, depth) == _shape(route, depth)
            ):
                raise ValueError(
                    f"{file}: Litestar does not support a catch-all next to "
                    f"{next(iter(other.files.values()))}"
                )


def _shape(route: Route, depth: int) -> list[str | None]:
    return [
        None if isinstance(segment[0], Param) else segment[0]
        for segment in route.segments[:depth]
    ]
