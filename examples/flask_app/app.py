"""Run with: cd examples/flask_app && uv run flask run --debug"""

from pathlib import Path

from flask import Flask

from unrouting.flask import add_file_routes

app = Flask(__name__)
add_file_routes(app, Path(__file__).parent / "routes")
