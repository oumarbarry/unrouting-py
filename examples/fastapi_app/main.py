"""Run with: cd examples/fastapi_app && uv run uvicorn main:app --reload"""

from pathlib import Path

from fastapi import FastAPI

from unrouting.fastapi import add_file_routes

app = FastAPI()
add_file_routes(app, Path(__file__).parent / "routes")
