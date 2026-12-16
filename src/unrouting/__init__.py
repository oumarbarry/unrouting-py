"""File-based routing for Python web frameworks.

A directory tree becomes a list of routes::

    routes/
    ├── index.py              → /
    ├── users/
    │   ├── index.py          → /users
    │   ├── [id].py           → /users/{id}
    │   └── [id].delete.py    → DELETE /users/{id}
    ├── files/[...path].py    → /files/{everything else}
    ├── (admin)/stats.py      → /stats
    └── _db.py                → ignored

Use ``unrouting.fastapi``, ``unrouting.flask``, ``unrouting.django`` or
``unrouting.litestar`` to register them, or ``load_routes`` to plug in another
framework.
"""

from ._core import HTTP_METHODS, Param, ParsedPath, Route, load_routes, parse_path

__all__ = [
    "HTTP_METHODS",
    "Param",
    "ParsedPath",
    "Route",
    "load_routes",
    "parse_path",
]
