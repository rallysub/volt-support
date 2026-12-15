from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.database import Db
from app.models import User
from app.schemas import AuthOut, Credentials
from app.security import hash_password, issue_token, unauthorized, verify_password

router = APIRouter(prefix="/auth", tags=["Аккаунт"])


@router.post("/register", response_model=AuthOut, status_code=status.HTTP_201_CREATED, summary="Создать аккаунт")
async def register(data: Credentials, request: Request, db: Db) -> AuthOut:
    encoded_password = await hash_password(data.password.get_secret_value())
    user = User(username=data.username, password_hash=encoded_password)
    db.add(user)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        existing_id = await db.scalar(select(User.id).where(User.username == data.username))
        if existing_id is None:
            raise
        raise HTTPException(status.HTTP_409_CONFLICT, "Этот логин уже занят.") from exc
    return issue_token(user, request.app.state.settings)


@router.post("/login", response_model=AuthOut, summary="Войти в аккаунт")
async def login(data: Credentials, request: Request, db: Db) -> AuthOut:
    user = await db.scalar(select(User).where(User.username == data.username))
    encoded_password = user.password_hash if user is not None else request.app.state.dummy_hash
    is_valid = await verify_password(data.password.get_secret_value(), encoded_password)
    if user is None or not is_valid:
        raise unauthorized("Неверный логин или пароль.")
    return issue_token(user, request.app.state.settings)
