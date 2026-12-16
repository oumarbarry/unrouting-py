import litestar


@litestar.post(status_code=200)
async def post() -> dict:
    return {"created": True}
