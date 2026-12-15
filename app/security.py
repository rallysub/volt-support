from datetime import UTC, datetime, timedelta
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash
from starlette.concurrency import run_in_threadpool

from app.config import Settings
from app.database import Db
from app.models import User
from app.schemas import AuthOut, UserOut

ALGORITHM = "HS256"
ISSUER = "volt-support"
password_hasher = PasswordHash.recommended()
bearer = HTTPBearer(auto_error=False)


async def hash_password(password: str) -> str:
    return await run_in_threadpool(password_hasher.hash, password)


async def verify_password(password: str, stored_hash: str) -> bool:
    return await run_in_threadpool(password_hasher.verify, password, stored_hash)


def issue_token(user: User, settings: Settings) -> AuthOut:
    now = datetime.now(UTC)
    token = jwt.encode(
        {"sub": str(user.id), "iss": ISSUER, "iat": now, "exp": now + timedelta(minutes=settings.access_token_minutes)},
        settings.jwt_secret.get_secret_value(),
        algorithm=ALGORITHM,
    )
    return AuthOut(access_token=token, user=UserOut.model_validate(user))


def unauthorized(detail: str = "Войдите в аккаунт, чтобы продолжить.") -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, detail, headers={"WWW-Authenticate": "Bearer"})


async def get_current_user(
    request: Request,
    db: Db,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> User:
    if credentials is None:
        raise unauthorized()

    settings: Settings = request.app.state.settings
    try:
        claims = jwt.decode(
            credentials.credentials,
            settings.jwt_secret.get_secret_value(),
            algorithms=[ALGORITHM],
            issuer=ISSUER,
            options={"require": ["sub", "iss", "iat", "exp"]},
        )
        user_id = int(claims["sub"])
    except (jwt.InvalidTokenError, ValueError) as exc:
        raise unauthorized("Сеанс входа истёк или токен недействителен.") from exc
    if not 0 < user_id <= 2**63 - 1:
        raise unauthorized()
    user = await db.get(User, user_id)
    if user is None:
        raise unauthorized()
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
