"""File-based routing for Flask."""

from __future__ import annotations

import uuid
from pathlib import Path

from flask import Blueprint, Flask

from ._core import check_call, converters, load_routes

__all__ = ["add_file_routes"]

_CONVERTERS = {str: "string", int: "int", float: "float", uuid.UUID: "uuid"}


def add_file_routes(app: Flask | Blueprint, directory: str | Path) -> None:
    """Register the files of *directory* as routes on *app*.

    Pass a ``Blueprint`` to set a prefix. Endpoints are named after the path and
    the method: ``users_id_get`` for ``get()`` in ``users/[id].py``.
    """
    endpoints: dict[str, Path] = {}
    for route in load_routes(directory):
        check_call(route)
        types = converters(route, _CONVERTERS)
        path = route.path(lambda p, types=types: f"<{types[p.name]}:{p.name}>")
        # Flask's automatic OPTIONS response would win over a custom handler.
        automatic_options = False if "options" in route.handlers else None
        # Flask adds HEAD to GET rules and takes the first rule that matches.
        for method, handler in sorted(
            route.handlers.items(), key=lambda item: item[0] != "head"
        ):
            file = route.files[method]
            # Blueprints refuse dots in endpoint names.
            endpoint = f"{route.name}_{method}".replace("-", "_").replace(".", "_")
            if endpoint in endpoints:
                raise ValueError(
                    f"{file}: the endpoint name {endpoint!r} is already used by "
                    f"{endpoints[endpoint]}, rename one of the files"
                )
            endpoints[endpoint] = file
            app.add_url_rule(
                path,
                endpoint=endpoint,
                view_func=handler,
                methods=[method.upper()],
                provide_automatic_options=automatic_options,
            )
