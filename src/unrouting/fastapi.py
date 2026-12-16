"""File-based routing for FastAPI."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, FastAPI

from ._core import Param, load_routes

__all__ = ["add_file_routes"]


def add_file_routes(app: FastAPI | APIRouter, directory: str | Path) -> None:
    """Register the files of *directory* as routes on *app*.

    Pass an ``APIRouter`` to set a prefix, tags or dependencies.
    """
    for route in load_routes(directory):
        path = route.path(_render)
        for method, handler in route.handlers.items():
            app.add_api_route(path, handler, methods=[method.upper()])


def _render(param: Param) -> str:
    return f"{{{param.name}:path}}" if param.catchall else f"{{{param.name}}}"
