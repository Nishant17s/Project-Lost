"""Chat query endpoint."""

from fastapi import APIRouter, Depends, Form
from sqlalchemy.orm import Session

from chatbot import Chatbot
from database import SessionLocal
from security import get_current_user
import state as app_state

router = APIRouter(prefix="", tags=["chat"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.post("/chat/")
def chat(
    query: str = Form(...),
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    chatbot = Chatbot(db, app_state.cv_engine, owner_id=user.id)
    return {"response": chatbot.process_query(query)}
