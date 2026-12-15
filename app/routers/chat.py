from uuid import UUID

from fastapi import APIRouter, HTTPException, Response, status
from sqlalchemy import delete, func, select

from app.bot import reply_to
from app.database import Db
from app.models import Message, Session
from app.schemas import ExchangeOut, MessageOut, SendMessage, SessionOut
from app.security import CurrentUser

router = APIRouter(prefix="/chat", tags=["Диалоги"])


async def require_owned_session(session_id: UUID, user_id: int, db: Db) -> None:
    owned_session = await db.scalar(
        select(Session.id).where(Session.id == session_id, Session.user_id == user_id)
    )
    if owned_session is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Диалог не найден.")


@router.post("/session", response_model=SessionOut, status_code=status.HTTP_201_CREATED, summary="Создать диалог")
async def create_session(db: Db, user: CurrentUser) -> SessionOut:
    session = Session(user_id=user.id)
    db.add(session)
    await db.commit()
    return SessionOut.model_validate(session)


@router.get("/sessions", response_model=list[SessionOut], summary="Получить список своих диалогов")
async def list_sessions(db: Db, user: CurrentUser) -> list[SessionOut]:
    first_message = (
        select(func.substr(Message.text, 1, 60))
        .where(Message.session_id == Session.id, Message.sender == "user")
        .order_by(Message.id)
        .limit(1)
        .scalar_subquery()
    )
    rows = await db.execute(
        select(Session.id, Session.created_at, first_message.label("title"))
        .where(Session.user_id == user.id)
        .order_by(Session.created_at.desc(), Session.id.desc())
    )
    return [SessionOut.model_validate(row) for row in rows]


@router.post("/message", response_model=ExchangeOut, summary="Отправить сообщение и получить ответ")
async def send_message(data: SendMessage, db: Db, user: CurrentUser) -> ExchangeOut:
    await require_owned_session(data.session_id, user.id, db)
    user_message = Message(session_id=data.session_id, sender="user", text=data.text)
    bot_message = Message(session_id=data.session_id, sender="bot", text=reply_to(data.text))
    db.add_all([user_message, bot_message])
    await db.commit()
    return ExchangeOut(
        user_message=MessageOut.model_validate(user_message),
        bot_message=MessageOut.model_validate(bot_message),
    )


@router.get("/history/{session_id}", response_model=list[MessageOut], summary="Получить историю диалога")
async def get_history(session_id: UUID, db: Db, user: CurrentUser) -> list[MessageOut]:
    await require_owned_session(session_id, user.id, db)
    records = await db.scalars(select(Message).where(Message.session_id == session_id).order_by(Message.id))
    return [MessageOut.model_validate(message) for message in records]


@router.delete("/history/{session_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Очистить историю диалога")
async def clear_history(session_id: UUID, db: Db, user: CurrentUser) -> Response:
    await require_owned_session(session_id, user.id, db)
    await db.execute(delete(Message).where(Message.session_id == session_id))
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
