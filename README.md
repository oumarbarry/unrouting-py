# unrouting

[![CI](https://github.com/oumarbarry/unrouting-py/actions/workflows/ci.yml/badge.svg)](https://github.com/oumarbarry/unrouting-py/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/unrouting.svg)](https://pypi.org/project/unrouting/)

File-based routing for FastAPI, Flask, Django and Litestar. The layout of a
`routes/` directory becomes your URL structure, and each file holds ordinary
handlers for the framework you already use.

Inspired by [unrouting](https://github.com/unjs/unrouting), the JavaScript
library by [Daniel Roe](https://github.com/danielroe), and by the file
conventions of Nuxt and Nitro.

```bash
uv add unrouting   # or: pip install unrouting
```

The package has no dependencies. It needs Python 3.10 or later and works with
FastAPI 0.110+, Flask 3.0+, Django 5.1+ and Litestar 2.12+.

## Files

```
routes/
├── index.py              → /
├── users/
│   ├── index.py          → /users
│   ├── me.py             → /users/me
│   ├── [id].py           → /users/{id}
│   └── [id].delete.py    → /users/{id}        (DELETE only)
├── files/
│   └── [...path].py      → /files/{anything/below}
├── (admin)/
│   └── stats.py          → /stats             (the group is not in the URL)
├── report-[year].py      → /report-{year}
└── _db.py                → ignored            ("_" or "." prefix)
```

Static files come first: `GET /users/me` uses `me.py`, not `[id].py`.

## Handlers

Handlers are functions named after the HTTP method: `get`, `post`, `put`,
`patch`, `delete`, `head` or `options`.

```python
# routes/users/[id].py
def get(id: int):
    return {"user": id}


def delete(id: int):
    return {"deleted": id}
```

You can also give each method its own file, as in Nitro. The function keeps the
name of the method:

```python
# routes/users/[id].delete.py
def delete(id: int):
    return {"deleted": id}
```

Both styles mix: `users.py` with `get` and `users.delete.py` make one URL with
two methods.

The type of a URL parameter comes from the annotation, `str` when there is none.
Behind a decorator that uses `functools.wraps`, only the annotations of the
decorated handler are visible.

## Frameworks

Relative directories start from the current working directory, so prefer an
absolute path such as `Path(__file__).parent / "routes"`.

### FastAPI

```python
from fastapi import FastAPI
from unrouting.fastapi import add_file_routes

app = FastAPI()
add_file_routes(app, "routes")
```

For a prefix, tags or dependencies, fill an `APIRouter` and include it:

```python
router = APIRouter(prefix="/api", tags=["v1"])
add_file_routes(router, "routes")
app.include_router(router)
```

### Flask

```python
from flask import Flask
from unrouting.flask import add_file_routes

app = Flask(__name__)
add_file_routes(app, "routes")
```

Pass a `Blueprint` for a prefix. Endpoints are named after the path and the
method: `url_for("users_id_get", id=3)`.

Parameter types: `str`, `int`, `float`, `uuid.UUID`.

### Django

```python
# urls.py
from unrouting.django import file_routes

urlpatterns = file_routes(BASE_DIR / "routes")
```

Handlers receive the request first:

```python
# routes/users/[id].py
def get(request, id: int):
    return JsonResponse({"user": id})
```

- Use `include()` for a prefix, and `reverse("users-id", kwargs={"id": 3})` for
  URLs.
- URLs have no trailing slash. Pass `trailing_slash=True` to get `/users/`.
- Handlers that share a URL must all be sync or all be async.
- Decorators work on each handler. Django reads a few of them before it knows the
  method, so the handlers of a URL have to agree: `csrf_exempt` (on `post`,
  `put`, `patch` and `delete`), `login_not_required`, `non_atomic_requests` and
  `no_append_slash`. A mismatch is an error at startup.
- With `LoginRequiredMiddleware`, the `login_url` and `redirect_field_name` of
  `@login_required` apply when every handler of the URL uses the same ones.

Parameter types: `str`, `int`, `uuid.UUID`.

### Litestar

```python
from litestar import Litestar
from unrouting.litestar import add_file_routes

app = Litestar()
add_file_routes(app, "routes")
```

Litestar wants a return annotation on every handler, and answers 204 without a
body to `DELETE`. Decorate a handler, without a path, when it needs options:

```python
# routes/users/[id].delete.py
import litestar


@litestar.delete(status_code=200)
async def delete(id: int) -> dict:
    return {"deleted": id}
```

Plain sync handlers run in a thread. Pass a `Router` for a prefix, guards or
dependencies.

Parameter types: `str`, `int`, `float`, `uuid.UUID`, `decimal.Decimal`, and the
`date`, `datetime`, `time` and `timedelta` types.

Two layouts are refused at startup because Litestar would send requests to the
wrong place: text and a parameter in one segment (`report-[year].py`), and
`[...path].py` in the same folder as `[id].py`.

## What stays different

The library maps files to routes and leaves the rest to the framework, so a few
answers differ:

| Request | FastAPI | Flask | Django | Litestar |
|---|---|---|---|---|
| `HEAD` when only `get` exists | 405 | 200 | 200 | 405 |
| `/users/` for the route `/users` | accepted | 404 | 404 | accepted |
| `/users/abc` when `id` is an `int` | 422 | 404 | 404 | 404 |
| `/files/` with `files/[...path].py` | accepted | 404 | 404 | 404 |
| value of `path` for `/files/a/b` | `a/b` | `a/b` | `a/b` | `/a/b` |
| `/users/4/x` with a root `[...path].py` and `users/[id].py` | catch-all | catch-all | catch-all | 404 |

> [!WARNING]
> With FastAPI and Flask, `DELETE /users/me` reaches the `delete` of
> `users/[id].py` with `id="me"` when `users/me.py` has no `delete` and `id` is a
> `str`. Django and Litestar answer 405.

## Errors at startup

The app refuses to start, with the path of the file, when:

- the directory does not exist
- a route file has no handler
- two files define the same method on the same URL
- `[id].py` and `[slug].py` sit side by side
- the handlers of a URL disagree on a parameter type, or use a type the
  framework cannot put in a URL (FastAPI validates types itself)
- an import is named like a method: write
  `from sqlalchemy import delete as delete_`

Route files are loaded from their path, not imported as a package: use absolute
imports (`from myapp.db import ...`).

## Other frameworks

`load_routes` gives you one sorted route per URL, ready to register:

```python
from unrouting import load_routes

for route in load_routes("routes"):
    path = route.path(lambda param: f"<{param.name}>")  # "/users/<id>"
    types = route.param_types()  # {"id": int}
    for method, handler in route.handlers.items():
        router.add(method.upper(), path, handler)
```

`parse_path("users/[id].delete.py")` parses a file name without opening the file.

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT
