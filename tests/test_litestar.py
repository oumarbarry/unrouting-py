from pathlib import Path

import litestar.params
import pytest
from litestar import Litestar, Router

from conftest import litestar_client, serve, write
from unrouting.litestar import add_file_routes

ROUTES = Path(__file__).parent / "routes" / "litestar"
GET = "async def get() -> dict: return {'ok': 'get'}\n"


@pytest.mark.filterwarnings("error")
def test_from_path_annotation(tmp_path):
    if not hasattr(litestar.params, "FromPath"):
        pytest.skip("added in Litestar 2.25")
    source = (
        "from litestar.params import FromPath\n"
        "async def get(id: FromPath[int]) -> dict: return {'id': id}\n"
    )
    write(tmp_path, {"[id].py": source})
    assert serve("litestar", tmp_path)("GET", "/3") == (200, {"id": 3})


def test_router_prefix():
    router = Router(path="/api", route_handlers=[])
    add_file_routes(router, ROUTES)
    call = litestar_client(Litestar([router]))
    assert call("GET", "/api") == (200, {"page": "home"})
    assert call("GET", "/api/users/42") == (200, {"user": 42})


def test_every_method(tmp_path):
    methods = ["get", "post", "put", "patch", "options"]
    source = "".join(
        f"async def {m}() -> dict: return {{'ok': '{m}'}}\n" for m in methods
    )
    source += "async def delete() -> None: ...\nasync def head() -> None: ...\n"
    write(tmp_path, {"a.py": source})
    call = serve("litestar", tmp_path)
    for method in methods:
        status, data = call(method.upper(), "/a")
        assert (status, data) == (201 if method == "post" else 200, {"ok": method})
    assert call("DELETE", "/a")[0] == 204
    assert call("HEAD", "/a")[0] == 200


@pytest.mark.filterwarnings("error")
def test_sync_handler_runs_in_a_thread(tmp_path):
    source = (
        "import threading\n"
        "def get() -> dict:\n"
        "    return {'thread': threading.current_thread().name}\n"
    )
    write(tmp_path, {"sync.py": source, "loop.py": "async " + source.split("\n", 1)[1]})
    loop = tmp_path / "loop.py"
    loop.write_text("import threading\n" + loop.read_text())
    call = serve("litestar", tmp_path)
    assert call("GET", "/sync")[1] != call("GET", "/loop")[1]


@pytest.mark.parametrize(
    ("kind", "value"),
    [
        ("str", "abc"),
        ("int", "3"),
        ("float", "1.5"),
        ("uuid.UUID", "7c9e6679-7425-40de-944b-e07fc1f90ae7"),
        ("datetime.date", "2026-12-16"),
        ("decimal.Decimal", "1.50"),
    ],
)
def test_converters(tmp_path, kind, value):
    source = (
        "import datetime, decimal, uuid\n"
        "import litestar\n"
        "@litestar.get()\n"
        f"async def get(x: {kind}) -> dict:\n"
        f"    assert type(x) is {kind}\n"
        "    return {'x': str(x)}\n"
    )
    write(tmp_path, {"[x].py": source})
    assert serve("litestar", tmp_path)("GET", f"/{value}") == (200, {"x": value})


@pytest.mark.parametrize(
    ("files", "message"),
    [
        (
            {"a.py": "import litestar\n@litestar.get('/b')\n" + GET},
            r"remove the path",
        ),
        (
            {"a.py": "import litestar\n@litestar.post()\n" + GET},
            r"get\(\) is decorated for POST",
        ),
        ({"report-[year].py": "async def get(year: int) -> dict: ...\n"}, "Litestar"),
        (
            {
                "users/[...path].py": "async def get(path: str) -> dict: ...\n",
                "users/[id]/posts.py": "async def get(id: int) -> dict: ...\n",
            },
            r"next to .*posts\.py",
        ),
        ({"[x].py": "async def get(x: complex) -> dict: ...\n"}, "complex.*expected"),
    ],
)
def test_startup_errors(tmp_path, files, message):
    write(tmp_path, files)
    with pytest.raises(ValueError, match=message) as error:
        serve("litestar", tmp_path)
    assert str(error.value).startswith(str(tmp_path.resolve() / next(iter(files))))


def test_catch_all_elsewhere_is_accepted(tmp_path):
    catchall = "async def get(path: str) -> dict: return {'path': path}\n"
    write(
        tmp_path,
        {
            "[...path].py": catchall,
            "files/me.py": GET,
            "files/[...path].py": catchall,
            "users/[id].py": "async def get(id: int) -> dict: return {'id': id}\n",
            "users/[id]/files/[...path].py": catchall,
        },
    )
    call = serve("litestar", tmp_path)
    assert call("GET", "/x/y") == (200, {"path": "/x/y"})
    assert call("GET", "/files/me") == (200, {"ok": "get"})
    assert call("GET", "/files/a/b") == (200, {"path": "/a/b"})
    assert call("GET", "/users/3") == (200, {"id": 3})
    assert call("GET", "/users/3/files/z") == (200, {"path": "/z"})
    assert call("GET", "/users/3/nope")[0] == 404


def test_native_differences(tmp_path):
    write(
        tmp_path,
        {
            "users/me.py": GET,
            "users/[id].delete.py": "async def delete(id: str) -> None: ...\n",
            "posts/[id].py": "async def get(id: int) -> dict: ...\n",
        },
    )
    call = serve("litestar", tmp_path)
    assert call("DELETE", "/users/me")[0] == 405
    assert call("GET", "/posts/abc")[0] == 404
    assert call("HEAD", "/users/me")[0] == 405
    assert call("GET", "/users/me/")[0] == 200


@pytest.mark.parametrize("returns", ["", " -> dict"])
def test_litestar_errors_give_the_file(tmp_path, returns):
    method = "delete" if returns else "get"
    write(tmp_path, {"a.py": f"async def {method}(){returns}: return {{}}\n"})
    with pytest.raises(ValueError, match=r"a\.py: .*(annotat|status code)"):
        serve("litestar", tmp_path)
