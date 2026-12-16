"""Run with: cd examples/litestar_app && uv run uvicorn app:app --reload"""

from pathlib import Path

from litestar import Litestar

from unrouting.litestar import add_file_routes

app = Litestar()
add_file_routes(app, Path(__file__).parent / "routes")
