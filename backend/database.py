"""SQLAlchemy models and persistence helpers.

Schema is SQLite for single-node deployments; DATABASE_URL can point at
PostgreSQL for larger deployments without code changes.
"""

import datetime
import json
import logging

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    text,
)
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from sqlalchemy import create_engine

from config import settings

logger = logging.getLogger("lostitem.db")

DATABASE_URL = settings.database_url

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    full_name = Column(String, nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)


class Item(Base):
    __tablename__ = "items"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, index=True, nullable=False)
    owner_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=True)
    reference_image_path = Column(String)
    features = Column(LargeBinary, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    # Location memory: where the camera last saw this item, and when
    last_seen_location = Column(String, nullable=True)
    last_seen_at = Column(DateTime, nullable=True)


class Event(Base):
    __tablename__ = "events"

    id = Column(Integer, primary_key=True, index=True)
    item_id = Column(Integer, index=True)
    event_type = Column(String)  # "LOST", "MOVED", "FOUND"
    timestamp = Column(DateTime, default=datetime.datetime.utcnow)
    clip_path = Column(String)
    description = Column(String)


class ItemConfidenceHistory(Base):
    """Persists per-item temporal confidence scores for the adaptive matcher."""

    __tablename__ = "item_confidence_history"

    id = Column(Integer, primary_key=True, index=True)
    item_name = Column(String, index=True)
    confidence_score = Column(Float, default=0.0)
    optimal_threshold = Column(Float, default=0.4)
    # JSON-encoded dict of location -> prior (stored as string)
    location_priors = Column(String, default="{}")
    updated_at = Column(
        DateTime,
        default=datetime.datetime.utcnow,
        onupdate=datetime.datetime.utcnow,
    )


class MatchingStatistics(Base):
    """Tracks true positives, false positives, and false negatives per item."""

    __tablename__ = "matching_statistics"

    id = Column(Integer, primary_key=True, index=True)
    item_name = Column(String, index=True)
    true_positives = Column(Integer, default=0)
    false_positives = Column(Integer, default=0)
    false_negatives = Column(Integer, default=0)
    detection_count = Column(Integer, default=0)
    updated_at = Column(
        DateTime,
        default=datetime.datetime.utcnow,
        onupdate=datetime.datetime.utcnow,
    )


class LocationHistory(Base):
    """Records each detection event with its location for location-prior learning."""

    __tablename__ = "location_history"

    id = Column(Integer, primary_key=True, index=True)
    item_name = Column(String, index=True)
    location = Column(String)
    detected_at = Column(DateTime, default=datetime.datetime.utcnow)


def _migrate_schema():
    """Idempotently add columns introduced after the DB file was first created.

    SQLite's create_all() does not alter existing tables, so a previously
    created lost_items.db must be upgraded in place.
    """
    try:
        with engine.connect() as conn:
            columns = {
                row[1] for row in conn.execute(text("PRAGMA table_info(items)"))
            }
    except Exception:
        return  # items table doesn't exist yet; create_all() handles fresh DBs

    additions = []
    if "last_seen_location" not in columns:
        additions.append(("last_seen_location", "VARCHAR"))
    if "last_seen_at" not in columns:
        additions.append(("last_seen_at", "DATETIME"))
    if "owner_id" not in columns:
        additions.append(("owner_id", "INTEGER"))
    for col_name, col_type in additions:
        with engine.begin() as conn:
            conn.execute(
                text(f"ALTER TABLE items ADD COLUMN {col_name} {col_type}")
            )
        logger.info("Added column items.%s", col_name)


def record_sighting(item_name: str, location: str):
    """Persist where a registered item was last seen by the camera.

    Updates the item's last-seen memory (Item.last_seen_location / last_seen_at)
    and logs a LocationHistory row whenever the location changes or the item
    hasn't been logged in a while. Callers should throttle this per item
    (the stream manager does) rather than calling on every frame.
    """
    db = SessionLocal()
    try:
        item = db.query(Item).filter(Item.name == item_name).first()
        if item is None:
            return
        now = datetime.datetime.utcnow()
        location_changed = item.last_seen_location != location
        last_logged = item.last_seen_at
        item.last_seen_location = location
        item.last_seen_at = now
        if (
            location_changed
            or last_logged is None
            or (now - last_logged).total_seconds() > 60
        ):
            db.add(
                LocationHistory(
                    item_name=item_name, location=location, detected_at=now
                )
            )
        db.commit()
    finally:
        db.close()


def save_matcher_state(item_name: str, confidence: float, threshold: float, priors: dict):
    """Persist the adaptive matcher's learned state for an item."""
    db = SessionLocal()
    try:
        row = (
            db.query(ItemConfidenceHistory)
            .filter(ItemConfidenceHistory.item_name == item_name)
            .first()
        )
        if row is None:
            row = ItemConfidenceHistory(item_name=item_name)
            db.add(row)
        row.confidence_score = float(confidence)
        row.optimal_threshold = float(threshold)
        row.location_priors = json.dumps(priors or {})
        db.commit()
    finally:
        db.close()


def load_matcher_state(item_name: str):
    """Return (confidence, threshold, priors) for an item, or None."""
    db = SessionLocal()
    try:
        row = (
            db.query(ItemConfidenceHistory)
            .filter(ItemConfidenceHistory.item_name == item_name)
            .first()
        )
        if row is None:
            return None
        try:
            priors = json.loads(row.location_priors or "{}")
        except json.JSONDecodeError:
            priors = {}
        return (row.confidence_score, row.optimal_threshold, priors)
    finally:
        db.close()


def record_match_stat(item_name: str, tp: int = 0, fp: int = 0, fn: int = 0):
    """Increment the persisted TP/FP/FN counters for an item."""
    db = SessionLocal()
    try:
        row = (
            db.query(MatchingStatistics)
            .filter(MatchingStatistics.item_name == item_name)
            .first()
        )
        if row is None:
            row = MatchingStatistics(
                item_name=item_name,
                true_positives=0,
                false_positives=0,
                false_negatives=0,
                detection_count=0,
            )
            db.add(row)
        row.true_positives = (row.true_positives or 0) + tp
        row.false_positives = (row.false_positives or 0) + fp
        row.false_negatives = (row.false_negatives or 0) + fn
        row.detection_count = (row.detection_count or 0) + 1
        db.commit()
    finally:
        db.close()


Base.metadata.create_all(bind=engine)
_migrate_schema()
