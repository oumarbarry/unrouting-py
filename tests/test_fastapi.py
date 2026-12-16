from pathlib import Path

from fastapi import APIRouter, FastAPI

from conftest import fastapi_client, serve, write
from unrouting.fastapi import add_file_routes

ROUTES = Path(__file__).parent / "routes" / "fastapi"


def test_router_carries_prefix_and_tags():
    router = APIRouter(prefix="/api", tags=["v1"])
    add_file_routes(router, ROUTES)
    app = FastAPI()
    app.include_router(router)
    call = fastapi_client(app)
    assert call("GET", "/api/users/42") == (200, {"user": 42})
    operation = app.openapi()["paths"]["/api/users/{id}"]["get"]
    assert operation["tags"] == ["v1"]
    assert operation["parameters"][0]["schema"]["type"] == "integer"


def test_mixed_segment(tmp_path):
    source = "def get(year: int): return {'year': year}\n"
    write(tmp_path, {"report-[year].py": source})
    assert serve("fastapi", tmp_path)("GET", "/report-2026") == (200, {"year": 2026})


def test_native_differences(tmp_path):
    write(
        tmp_path,
        {
            "users/me.py": "def get(): return {}\n",
            "users/[id].delete.py": "def delete(id: str): return {'deleted': id}\n",
            "posts/[id].py": "def get(id: int): return {}\n",
        },
    )
    call = serve("fastapi", tmp_path)
    assert call("DELETE", "/users/me") == (200, {"deleted": "me"})
    assert call("GET", "/posts/abc")[0] == 422
    assert call("HEAD", "/users/me")[0] == 405
    assert call("GET", "/users/me/")[0] == 200
