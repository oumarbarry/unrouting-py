# Litestar keeps the leading slash of path parameters.
async def get(path: str) -> dict:
    return {"path": path.removeprefix("/")}
