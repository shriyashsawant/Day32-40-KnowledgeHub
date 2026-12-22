"""Small JWT login for the local KnowledgeHub demo."""

from datetime import datetime, timedelta, timezone

import jwt
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from knowledge_hub.config import settings
from knowledge_hub.config.settings import JWT_EXPIRE_MINUTES, JWT_SECRET_KEY
from knowledge_hub.data.claim_intake import CUSTOMERS
from knowledge_hub.schemas import LoginRequest, LoginResponse

ALGORITHM = "HS256"
USERS = {
    settings.OFFICER_USERNAME: {"password": settings.OFFICER_PASSWORD, "role": "claims_officer"},
    settings.REVIEWER_USERNAME: {"password": settings.REVIEWER_PASSWORD, "role": "claims_reviewer"},
    settings.CUSTOMER_USERNAME: {"password": settings.CUSTOMER_PASSWORD, "role": "customer"},
}
bearer = HTTPBearer(auto_error=False)
router = APIRouter(prefix="/auth", tags=["authentication"])


def create_access_token(username: str, role: str) -> str:
    """Sign a short-lived token containing the authenticated username and role."""
    expires = datetime.now(timezone.utc) + timedelta(minutes=JWT_EXPIRE_MINUTES)
    # sub identifies the account. exp tells PyJWT when to reject the token.
    payload = {"sub": username, "role": role, "exp": expires}
    return jwt.encode(payload, JWT_SECRET_KEY, algorithm=ALGORITHM)


@router.post("/login")
def login(request: LoginRequest) -> LoginResponse:
    """Validate one configured demo account and issue a JWT."""
    user = USERS.get(request.username)
    if not user or request.password != user["password"]:
        raise HTTPException(status_code=401, detail="Incorrect username or password")
    return LoginResponse(
        access_token=create_access_token(request.username, user["role"]),
        username=request.username,
        role=user["role"],
    )


def token_identity(token: str) -> dict[str, str] | None:
    """Validate a token for API authorization and Streamlit page navigation."""
    try:
        payload = jwt.decode(
            token, JWT_SECRET_KEY, algorithms=[ALGORITHM],
            options={"require": ["sub", "role", "exp"]},
        )
    except jwt.PyJWTError:
        return None
    # Reject a token if the account was removed or its role changed.
    username = payload["sub"]
    user = USERS.get(username)
    if not user or user["role"] != payload["role"]:
        return None
    return {"username": username, "role": user["role"]}


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> dict[str, str]:
    """FastAPI reads the Authorization header before calling a protected route."""
    user = token_identity(credentials.credentials) if credentials else None
    if user:
        return user
    raise HTTPException(
        status_code=401,
        detail="Sign in to continue.",
        headers={"WWW-Authenticate": "Bearer"},
    )


@router.get("/me")
def me(user=Depends(current_user)) -> dict[str, str]:
    """Return the identity represented by the current token."""
    return user


@router.get("/customer-profiles")
def customer_profiles(user: dict = Depends(current_user)) -> dict:
    """Return the fictional customer profiles available to the demo customer."""
    if user["role"] != "customer":
        raise HTTPException(403, "Customer access required.")
    return {"customers": CUSTOMERS}


def require_staff(user: dict = Depends(current_user)) -> dict:
    """Officers and reviewers can access the claims workflow."""
    if user["role"] not in ("claims_officer", "claims_reviewer"):
        raise HTTPException(403, "Staff access required.")
    return user


def require_officer(user: dict = Depends(current_user)) -> dict:
    """Only an officer can register or return customer submissions."""
    if user["role"] != "claims_officer":
        raise HTTPException(403, "Claims officer access required.")
    return user


def require_customer(user: dict = Depends(current_user)) -> dict:
    """Only a customer account can submit or answer customer requests."""
    if user["role"] != "customer":
        raise HTTPException(403, "Customer access required.")
    return user


def require_reviewer(user: dict = Depends(current_user)) -> dict:
    """Only a reviewer can record a decision."""
    if user["role"] != "claims_reviewer":
        raise HTTPException(403, "Reviewer access required.")
    return user
