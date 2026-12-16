import sys
import uuid

import pytest

from conftest import write
from unrouting import Param, load_routes, parse_path

GET = "def get(): ...\n"


@pytest.mark.parametrize(
    ("file", "segments", "method"),
    [
        ("index.py", (), None),
        ("users.py", (("users",),), None),
        ("users/index.py", (("users",),), None),
        ("users/[id].py", (("users",), (Param("id"),)), None),
        ("files/[...path].py", (("files",), (Param("path", catchall=True),)), None),
        ("report-[year].py", (("report-", Param("year")),), None),
        ("(admin)/stats.py", (("stats",),), None),
        ("(admin)/index.py", (), None),
        ("robots.txt.py", (("robots.txt",),), None),
        ("users.delete.py", (("users",),), "delete"),
        ("users/index.post.py", (("users",),), "post"),
        ("index.get.py", (), "get"),
        ("[...path].get.py", ((Param("path", catchall=True),),), "get"),
        ("delete.py", (("delete",),), None),
        ("index/me.py", (("index",), ("me",)), None),
    ],
)
def test_parse_path(file, segments, method):
    parsed = parse_path(file)
    assert parsed.segments == segments
    assert parsed.method == method


@pytest.mark.parametrize(
    ("file", "message"),
    [
        ("{id}.py", r"use \[id\]"),
        ("<int:id>.py", "not allowed"),
        ("report(1).py", "not allowed"),
        ("[[id]].py", "optional"),
        ("[id]+.py", "repeatable"),
        ("[user-id].py", "identifier"),
        ("[class].py", "identifier"),
        ("[année].py", "identifier"),
        ("[].py", "identifier"),
        ("[...].py", "identifier"),
        ("[id.py", "bracket"),
        ("[...path]/edit.py", "last"),
        ("x-[...path].py", "alone"),
        ("[id]/posts/[id].py", "twice"),
        ("users.DELETE.py", "lowercase"),
    ],
)
def test_parse_path_errors(file, message):
    with pytest.raises(ValueError, match=message) as error:
        parse_path(file)
    assert str(error.value).startswith(file)


def test_routes_are_sorted_and_named(tmp_path):
    names = ["[...path]", "index", "users/[id]", "users/me", "users/report-[year]"]
    write(tmp_path, {f"{name}.py": GET for name in names})
    routes = load_routes(tmp_path)
    assert [r.path(lambda p: f"<{p.name}>") for r in routes] == [
        "/",
        "/users/me",
        "/users/report-<year>",
        "/users/<id>",
        "/<path>",
    ]
    assert [r.name for r in routes] == [
        "index",
        "users-me",
        "users-report-year",
        "users-id",
        "path",
    ]


def test_private_and_dot_files_are_not_loaded(tmp_path):
    boom = "raise RuntimeError\n"
    write(
        tmp_path,
        {
            "index.py": GET,
            "_db.py": boom,
            "_lib/x.py": boom,
            "__init__.py": boom,
            "._index.py": boom,
            ".ipynb_checkpoints/index.py": boom,
        },
    )
    assert len(load_routes(tmp_path)) == 1


def test_files_of_one_url_are_merged(tmp_path):
    write(
        tmp_path,
        {
            "users.py": GET,
            "users.delete.py": "def delete(): ...\n",
            "users/index.post.py": "def post(): ...\n",
            "(admin)/users.put.py": "def put(): ...\n",
        },
    )
    [route] = load_routes(str(tmp_path))
    assert set(route.handlers) == {"get", "delete", "post", "put"}
    assert route.files["delete"] == tmp_path.resolve() / "users.delete.py"


@pytest.mark.parametrize(
    ("files", "message"),
    [
        ({"a.py": "x = 1\n"}, "no HTTP handler"),
        ({"a.delete.py": GET}, r"only define delete\(\)"),
        ({"a.delete.py": GET + "def delete(): ...\n"}, r"only define delete\(\)"),
        ({"a.py": GET, "a/index.py": GET}, "already defined"),
        ({"a.get.py": GET, "(x)/a.py": GET}, "already defined"),
        (
            {"[id].get.py": GET, "[slug].delete.py": "def delete(): ...\n"},
            "same URL",
        ),
        ({"a.py": "from shutil import copy\nfrom _fake import delete\n"}, "import"),
        ({"a.py": "from _fake import delete\n" + GET}, "import"),
    ],
)
def test_startup_errors(tmp_path, monkeypatch, files, message):
    fake = write(tmp_path / "lib", {"_fake.py": "def delete(): ...\n"})
    monkeypatch.syspath_prepend(fake)
    root = write(tmp_path / "routes", files)
    with pytest.raises(ValueError, match=message) as error:
        load_routes(root)
    assert str(error.value).startswith(str(root.resolve()))


def test_missing_directory(tmp_path):
    with pytest.raises(FileNotFoundError, match="nope"):
        load_routes(tmp_path / "nope")


def test_handler_built_by_another_module_is_kept(tmp_path):
    source = "from functools import partial\nget = partial(dict, a=1)\n"
    write(tmp_path, {"a.py": source})
    assert load_routes(tmp_path)[0].handlers["get"]() == {"a": 1}


def test_import_error_is_not_hidden(tmp_path):
    write(tmp_path, {"a.py": "import does_not_exist\n"})
    with pytest.raises(ModuleNotFoundError):
        load_routes(tmp_path)
    assert not [m for m, v in sys.modules.items() if tmp_path.name in str(v)]


def test_same_file_names_in_two_trees(tmp_path):
    source = "def get(): return {}\n"
    for version in ("1", "2"):
        write(tmp_path / version, {"users.py": source.format(version)})
    one, two = (load_routes(tmp_path / v)[0].handlers["get"] for v in ("1", "2"))
    assert (one(), two()) == (1, 2)
    assert one.__module__ != two.__module__
    assert sys.modules[one.__module__].__file__ != sys.modules[two.__module__].__file__


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("def get(id: int): ...", int),
        ("def get(id): ...", str),
        ("def get(): ...", str),
        ("def get(id): ...\ndef put(id: int): ...", int),
        ("from __future__ import annotations\ndef get(id: int): ...", int),
        ("from typing import Annotated\ndef get(id: Annotated[int, 'x']): ...", int),
        ("import uuid\ndef get(id: 'uuid.UUID'): ...", uuid.UUID),
        (
            "from __future__ import annotations\n"
            "from typing import TYPE_CHECKING\n"
            "if TYPE_CHECKING:\n    from x import Reply\n"
            "def get(id: int) -> Reply: ...",
            int,
        ),
        (
            "from functools import wraps\n"
            "def deco(f):\n"
            "    @wraps(f)\n"
            "    def inner(*a, **k): return f(*a, **k)\n"
            "    return inner\n"
            "@deco\ndef get(id: int): ...",
            int,
        ),
    ],
)
def test_param_types(tmp_path, source, expected):
    write(tmp_path, {"[id].py": source})
    assert load_routes(tmp_path)[0].param_types() == {"id": expected}


def test_conflicting_param_types(tmp_path):
    write(
        tmp_path,
        {
            "[id].get.py": "def get(id: int): ...\n",
            "[id].delete.py": "def delete(id: str): ...\n",
        },
    )
    [route] = load_routes(tmp_path)
    with pytest.raises(ValueError, match=r"'id' is annotated str .* and int"):
        route.param_types()


def test_unresolvable_param_type(tmp_path):
    source = "from __future__ import annotations\ndef get(id: Nope): ...\n"
    write(tmp_path, {"[id].py": source})
    with pytest.raises(ValueError, match="Nope"):
        load_routes(tmp_path)[0].param_types()


@pytest.mark.parametrize(
    "source",
    [
        "from _fake_orm import delete\ndef delete(): ...\n",
        "from _fake_orm import *\n",
        "from _fake_orm import other as get\n",
        "try:\n    from _fake_orm import delete\nexcept ImportError: ...\n",
    ],
)
def test_imports_named_like_a_method(tmp_path, monkeypatch, source):
    fake = {"_fake_orm.py": "def delete(): ...\ndef other(): ...\n"}
    monkeypatch.syspath_prepend(write(tmp_path / "lib", fake))
    root = write(tmp_path / "routes", {"a.py": source})
    with pytest.raises(ValueError, match="import"):
        load_routes(root)


def test_import_inside_a_handler_is_fine(tmp_path):
    source = "def get():\n    from shutil import copy as delete\n    return delete\n"
    write(tmp_path, {"a.py": source})
    assert set(load_routes(tmp_path)[0].handlers) == {"get"}


def test_specific_mixed_segments_come_first(tmp_path):
    names = ["[x].json", "[x].min.json", "report-[y]", "report-summary-[y]"]
    write(tmp_path, {f"{name}.py": GET for name in names})
    paths = [r.path(lambda p: f"<{p.name}>") for r in load_routes(tmp_path)]
    assert paths.index("/report-summary-<y>") < paths.index("/report-<y>")
    assert paths.index("/<x>.min.json") < paths.index("/<x>.json")


def test_module_names_are_unique_per_file(tmp_path):
    write(
        tmp_path,
        {
            "users.delete.py": "def delete(): ...\n",
            "users/delete.py": GET,
            "users/delete.get.put.py": "def put(): ...\n",
        },
    )
    modules = {
        handler.__module__
        for route in load_routes(tmp_path)
        for handler in route.handlers.values()
    }
    assert len(modules) == 3


def test_symlinked_folders_are_followed(tmp_path):
    shared = write(tmp_path / "shared", {"a.py": GET})
    root = write(tmp_path / "routes", {"index.py": GET})
    (root / "linked").symlink_to(shared, target_is_directory=True)
    assert [r.name for r in load_routes(root)] == ["index", "linked-a"]
