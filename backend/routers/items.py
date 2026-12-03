"""Item registration, listing, deletion, and history."""

import logging
import os
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from PIL import Image, UnidentifiedImageError
from sqlalchemy.orm import Session

from config import settings
from database import Item, LocationHistory, SessionLocal
from security import get_current_user
import state as app_state

logger = logging.getLogger("lostitem.items")

router = APIRouter(prefix="", tags=["items"])

REFERENCE_DIR = "reference_images"
ALLOWED_TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _serialize(item: Item) -> dict:
    return {
        "id": item.id,
        "name": item.name,
        "owner_id": item.owner_id,
        "reference_image": f"/items/image/{os.path.basename(item.reference_image_path)}",
        "created_at": item.created_at.isoformat() if item.created_at else None,
        "last_seen_location": item.last_seen_location,
        "last_seen_at": item.last_seen_at.isoformat() if item.last_seen_at else None,
    }


def _save_reference(file: UploadFile) -> str:
    """Validate and persist an uploaded reference image; returns its path."""
    if file.content_type not in ALLOWED_TYPES:
        raise HTTPException(
            status_code=415, detail="Only JPEG, PNG or WebP images are accepted"
        )

    os.makedirs(REFERENCE_DIR, exist_ok=True)
    unique_filename = (
        f"{uuid.uuid4()}_"
        f"{os.path.basename(file.filename or 'upload')}"
    )
    file_location = os.path.join(REFERENCE_DIR, unique_filename)

    size = 0
    with open(file_location, "wb") as buffer:
        while chunk := file.file.read(1024 * 1024):
            size += len(chunk)
            if size > settings.max_upload_bytes:
                buffer.close()
                os.remove(file_location)
                raise HTTPException(
                    status_code=413,
                    detail=f"Image too large (max {settings.max_upload_bytes // (1024*1024)}MB)",
                )
            buffer.write(chunk)

    # Verify it is a real, readable image (magic bytes, not extension)
    try:
        with Image.open(file_location) as img:
            img.verify()
    except (UnidentifiedImageError, OSError):
        os.remove(file_location)
        raise HTTPException(status_code=415, detail="File is not a valid image")
    return file_location


@router.post("/register_item/", status_code=201)
def register_item(
    name: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    name = name.strip()
    if not 1 <= len(name) <= 64:
        raise HTTPException(status_code=422, detail="Item name must be 1-64 characters")

    if (
        db.query(Item)
        .filter(Item.owner_id == user.id, Item.name == name)
        .first()
    ):
        raise HTTPException(
            status_code=409, detail=f"You already registered an item named '{name}'"
        )

    file_location = _save_reference(file)

    new_item = Item(name=name, owner_id=user.id, reference_image_path=file_location)
    db.add(new_item)
    db.commit()
    db.refresh(new_item)

    try:
        app_state.cv_engine.register_object(file_location, name, owner_id=user.id)
    except Exception:
        logger.exception("Error registering object with CV engine")
        # Keep the DB row; the engine can be reloaded from it on restart.

    return {"message": f"Item {name} registered successfully", "id": new_item.id}


@router.get("/items/")
def get_items(db: Session = Depends(get_db), user=Depends(get_current_user)):
    items = db.query(Item).filter(Item.owner_id == user.id).all()
    return [_serialize(i) for i in items]


@router.delete("/items/{item_id}")
def delete_item(
    item_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    item = db.query(Item).filter(Item.id == item_id).first()
    if not item or item.owner_id != user.id:
        raise HTTPException(status_code=404, detail="Item not found")

    # Remove from CV Engine
    if app_state.cv_engine is not None:
        app_state.cv_engine.remove_object(
            app_state.cv_engine.item_key(user.id, item.name)
        )

    # Remove file
    try:
        if os.path.exists(item.reference_image_path):
            os.remove(item.reference_image_path)
    except OSError:
        logger.exception("Error deleting file")

    db.delete(item)
    db.commit()
    return {"message": f"Item {item.name} deleted successfully"}


@router.get("/items/{item_id}/history")
def item_history(
    item_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    item = db.query(Item).filter(Item.id == item_id).first()
    if not item or item.owner_id != user.id:
        raise HTTPException(status_code=404, detail="Item not found")

    rows = (
        db.query(LocationHistory)
        .filter(LocationHistory.item_name == item.name)
        .order_by(LocationHistory.detected_at.desc())
        .limit(100)
        .all()
    )
    return [
        {
            "location": r.location,
            "detected_at": r.detected_at.isoformat() if r.detected_at else None,
        }
        for r in rows
    ]


@router.get("/items/image/{filename}")
def get_item_image(
    filename: str,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    """Serve a reference image only to its owner."""
    safe = os.path.basename(filename)
    item = (
        db.query(Item)
        .filter(Item.reference_image_path.endswith(safe))
        .first()
    )
    if not item or (item.owner_id != user.id):
        raise HTTPException(status_code=404, detail="Not found")
    path = os.path.join(REFERENCE_DIR, safe)
    if not os.path.exists(path):
        raise HTTPException(status_code=404, detail="Not found")
    return FileResponse(path)
