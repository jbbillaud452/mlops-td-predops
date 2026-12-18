from typing import Optional

from auth_utils import check_token
from fastapi import FastAPI, Header, HTTPException, Response

app = FastAPI(title="Auth Service")


def check(token: Optional[str], required_role: str) -> Response:
    if not token:
        raise HTTPException(status_code=401)
    try:
        role = check_token(token, required_role)
    except PermissionError:
        raise HTTPException(status_code=403)
    return Response(status_code=200, headers={"X-User-Role": role})


@app.get("/check")
def check_user(token: Optional[str] = Header(default=None)):
    return check(token, "user")


@app.get("/check/admin")
def check_admin(token: Optional[str] = Header(default=None)):
    return check(token, "admin")
