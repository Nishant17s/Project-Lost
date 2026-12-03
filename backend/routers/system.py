"""System endpoints: camera config, feedback, performance, health."""

from fastapi import APIRouter, Depends, Form, HTTPException
from sqlalchemy.orm import Session

from database import Item, SessionLocal, record_match_stat
from security import get_current_user
import state as app_state
from state import get_camera_source, set_camera_source

router = APIRouter(prefix="", tags=["system"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Camera configuration
# ---------------------------------------------------------------------------

@router.get("/config/camera")
async def get_camera_config(user=Depends(get_current_user)):
    return {"source": get_camera_source()}


@router.post("/config/camera")
async def config_camera(
    source: str = Form(...),
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    try:
        value = int(source)
    except ValueError:
        if not source.startswith(("rtsp://", "http://", "https://")):
            raise HTTPException(
                status_code=422, detail="Source must be a webcam index or an RTSP/HTTP URL"
            )
        value = source
    set_camera_source(value)
    return {"message": f"Camera source updated to {value}"}


# ---------------------------------------------------------------------------
# Feedback (improves the adaptive matcher over time)
# ---------------------------------------------------------------------------

def _resolve_item_key(item_name: str, db: Session, user) -> str:
    item = (
        db.query(Item)
        .filter(Item.owner_id == user.id, Item.name == item_name)
        .first()
    )
    if item is None:
        raise HTTPException(status_code=404, detail=f"No item named '{item_name}'")
    return app_state.cv_engine.item_key(user.id, item_name)


@router.post("/feedback/correct/")
def feedback_correct(
    item_name: str = Form(...),
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    key = _resolve_item_key(item_name, db, user)
    app_state.cv_engine.feedback_correct_match(key)
    record_match_stat(item_name, tp=1)
    return {"message": f"Recorded correct match for '{item_name}'"}


@router.post("/feedback/wrong/")
def feedback_wrong(
    item_name: str = Form(...),
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    key = _resolve_item_key(item_name, db, user)
    app_state.cv_engine.feedback_wrong_match(key)
    record_match_stat(item_name, fp=1)
    return {"message": f"Recorded wrong match for '{item_name}'"}


@router.post("/feedback/missed/")
def feedback_missed(
    item_name: str = Form(...),
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    key = _resolve_item_key(item_name, db, user)
    app_state.cv_engine.feedback_missed_item(key)
    record_match_stat(item_name, fn=1)
    return {"message": f"Recorded missed detection for '{item_name}'"}


@router.get("/performance/")
def get_performance(user=Depends(get_current_user)):
    return app_state.cv_engine.get_performance_summary()
