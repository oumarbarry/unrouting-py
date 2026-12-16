from pathlib import Path

import pytest
from flask import Blueprint, Flask, url_for

from conftest import flask_client, serve, write
from unrouting.flask import add_file_routes

ROUTES = Path(__file__).parent / "routes" / "flask"


def test_blueprint_prefix_and_endpoint_names():
    blueprint = Blueprint("api", __name__, url_prefix="/api")
    add_file_routes(blueprint, ROUTES)
    app = Flask(__name__)
    app.register_blueprint(blueprint)
    assert flask_client(app)("GET", "/api/users/42") == (200, {"user": 42})
    with app.test_request_context():
        assert url_for("api.index_get") == "/api/"
        assert url_for("api.users_id_delete", id=3) == "/api/users/3"


def test_two_routes_with_the_same_endpoint_name(tmp_path):
    source = "def get(id=None): return {}\n"
    write(tmp_path, {"users/id.py": source, "users/[id].py": source})
    with pytest.raises(ValueError, match=r"users_id_get.*users/id\.py"):
        serve("flask", tmp_path)


def test_dotted_file_name_in_a_blueprint(tmp_path):
    write(tmp_path, {"robots.txt.py": "def get(): return {}\n"})
    add_file_routes(Blueprint("b", __name__), tmp_path)


def test_custom_options_handler(tmp_path):
    write(
        tmp_path,
        {
            "a.get.py": "def get(): return {}\n",
            "a.options.py": "def options(): return {'custom': True}\n",
            "b.py": "def get(): return {}\n",
        },
    )
    call = serve("flask", tmp_path)
    assert call("OPTIONS", "/a") == (200, {"custom": True})
    assert call("OPTIONS", "/b") == (200, None)


@pytest.mark.parametrize(
    ("kind", "value", "expected"),
    [
        ("str", "abc", "abc"),
        ("int", "3", "3"),
        ("float", "1.5", "1.5"),
        ("uuid.UUID", "7c9e6679-7425-40de-944b-e07fc1f90ae7", None),
    ],
)
def test_converters(tmp_path, kind, value, expected):
    source = (
        "import uuid\n"
        f"def get(x: {kind}):\n"
        f"    assert type(x) is {kind}\n"
        "    return {'x': str(x)}\n"
    )
    write(tmp_path, {"[x].py": source})
    call = serve("flask", tmp_path)
    assert call("GET", f"/{value}") == (200, {"x": expected or value})


@pytest.mark.parametrize(
    ("file", "source", "message"),
    [
        ("[d].py", "from datetime import date\ndef get(d: date): ...\n", "date.*str"),
        ("[...p].py", "def get(p: int): ...\n", "int.*str"),
        ("[id].py", "def get(): ...\n", "does not match its URL.*'id'"),
        ("a.py", "def get(id): ...\n", "does not match its URL.*'id'"),
    ],
)
def test_startup_errors(tmp_path, file, source, message):
    write(tmp_path, {file: source})
    with pytest.raises(ValueError, match=message) as error:
        serve("flask", tmp_path)
    assert str(error.value).startswith(str(tmp_path.resolve() / file))


def test_decorators_may_change_arguments(tmp_path):
    source = (
        "from functools import wraps\n"
        "def load_user(f):\n"
        "    @wraps(f)\n"
        "    def inner(id, **kwargs):\n"
        "        return f(user={'id': id}, **kwargs)\n"
        "    return inner\n"
        "def bare(f):\n"
        "    return lambda **kwargs: f(**kwargs)\n"
        "@load_user\n"
        "def get(user): return user\n"
        "@bare\n"
        "def delete(id): return {'deleted': id}\n"
    )
    write(tmp_path, {"[id].py": source})
    call = serve("flask", tmp_path)
    assert call("GET", "/3") == (200, {"id": "3"})
    assert call("DELETE", "/3") == (200, {"deleted": "3"})


def test_async_and_mixed_segment(tmp_path):
    source = "async def get(year: int): return {'year': year}\n"
    write(tmp_path, {"report-[year].py": source})
    assert serve("flask", tmp_path)("GET", "/report-2026") == (200, {"year": 2026})


def test_native_differences(tmp_path):
    write(
        tmp_path,
        {
            "users/me.py": "def get(): return {}\n",
            "users/[id].delete.py": "def delete(id: str): return {'deleted': id}\n",
            "posts/[id].py": "def get(id: int): return {}\n",
        },
    )
    call = serve("flask", tmp_path)
    assert call("DELETE", "/users/me") == (200, {"deleted": "me"})
    assert call("GET", "/posts/abc")[0] == 404
    assert call("HEAD", "/users/me")[0] == 200
    assert call("GET", "/users/me/")[0] == 404


def test_custom_head_handler(tmp_path):
    source = "def get(): return {}\ndef head(): return '', 204\n"
    write(tmp_path, {"a.py": source})
    call = serve("flask", tmp_path)
    assert call("HEAD", "/a")[0] == 204
    assert call("GET", "/a")[0] == 200


def test_class_based_view_parameter_type(tmp_path):
    source = (
        "from flask.views import MethodView\n"
        "class User(MethodView):\n"
        "    def get(self, id: int): return {'id': id}\n"
        "get = User.as_view('user')\n"
    )
    write(tmp_path, {"[id].py": source})
    assert serve("flask", tmp_path)("GET", "/3") == (200, {"id": 3})
