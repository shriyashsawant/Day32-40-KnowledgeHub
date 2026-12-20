"""Small JWT login for the local KnowledgeHub demo."""

from datetime import datetime, timedelta, timezone
from typing import Annotated

import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from knowledge_hub.config.settings import (
    CUSTOMER_PASSWORD,
    CUSTOMER_USERNAME,
    JWT_EXPIRE_MINUTES,
    JWT_SECRET_KEY,
    OFFICER_PASSWORD,
    OFFICER_USERNAME,
    REVIEWER_PASSWORD,
    REVIEWER_USERNAME,
)
from knowledge_hub.schemas import LoginRequest, LoginResponse

ALGORITHM = "HS256"
USERS = {
    OFFICER_USERNAME: {"password": OFFICER_PASSWORD, "role": "claims_officer"},
    REVIEWER_USERNAME: {"password": REVIEWER_PASSWORD, "role": "claims_reviewer"},
    CUSTOMER_USERNAME: {"password": CUSTOMER_PASSWORD, "role": "customer"},
}
bearer = HTTPBearer(auto_error=False)
router = APIRouter(prefix="/auth", tags=["authentication"])


def create_access_token(username: str, role: str) -> str:
    """Sign a short-lived token containing the authenticated username and role."""
    expires = datetime.now(timezone.utc) + timedelta(minutes=JWT_EXPIRE_MINUTES)
    return jwt.encode({"sub": username, "role": role, "exp": expires}, JWT_SECRET_KEY, algorithm=ALGORITHM)


@router.post("/login", response_model=LoginResponse)
def login(request: LoginRequest) -> LoginResponse:
    """Validate one configured demo account and issue a JWT."""
    user = USERS.get(request.username)
    if not user or request.password != user["password"]:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Incorrect username or password")
    return LoginResponse(
        access_token=create_access_token(request.username, user["role"]),
        username=request.username,
        role=user["role"],
    )


def current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> dict[str, str]:
    """Decode and validate the bearer token on protected endpoints."""
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Sign in to continue.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None:
        raise unauthorized
    try:
        payload = jwt.decode(credentials.credentials, JWT_SECRET_KEY, algorithms=[ALGORITHM])
        username = payload.get("sub")
        role = payload.get("role")
        user = USERS.get(username)
        if not user or user["role"] != role:
            raise unauthorized
        return {"username": username, "role": role}
    except jwt.PyJWTError as error:
        raise unauthorized from error


@router.get("/me")
def me(user=Depends(current_user)) -> dict[str, str]:
    """Return the identity represented by the current token."""
    return user


def require_roles(*roles: str):
    """Return a FastAPI dependency that accepts only the listed roles."""
    def check(user: Annotated[dict[str, str], Depends(current_user)]) -> dict[str, str]:
        if user["role"] not in roles:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not have access to this action.")
        return user

    return check
