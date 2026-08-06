from sqlalchemy import create_engine, Column, Integer, String, DateTime, LargeBinary, Float, text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
import datetime

DATABASE_URL = "sqlite:///./lost_items.db"

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

class Item(Base):
    __tablename__ = "items"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, index=True)
    reference_image_path = Column(String)
    # Store feature vector as bytes or JSON string if needed
    features = Column(LargeBinary, nullable=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow)
    # Location memory: where the camera last saw this item, and when
    last_seen_location = Column(String, nullable=True)
    last_seen_at = Column(DateTime, nullable=True)

class Event(Base):
    __tablename__ = "events"
    id = Column(Integer, primary_key=True, index=True)
    item_id = Column(Integer, index=True)
    event_type = Column(String) # "LOST", "MOVED", "FOUND"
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
    updated_at = Column(DateTime, default=datetime.datetime.utcnow,
                        onupdate=datetime.datetime.utcnow)

class MatchingStatistics(Base):
    """Tracks true positives, false positives, and false negatives per item."""
    __tablename__ = "matching_statistics"
    id = Column(Integer, primary_key=True, index=True)
    item_name = Column(String, index=True)
    true_positives = Column(Integer, default=0)
    false_positives = Column(Integer, default=0)
    false_negatives = Column(Integer, default=0)
    detection_count = Column(Integer, default=0)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow,
                        onupdate=datetime.datetime.utcnow)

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

    missing = []
    if "last_seen_location" not in columns:
        missing.append(("last_seen_location", "VARCHAR"))
    if "last_seen_at" not in columns:
        missing.append(("last_seen_at", "DATETIME"))
    for col_name, col_type in missing:
        with engine.begin() as conn:
            conn.execute(
                text(f"ALTER TABLE items ADD COLUMN {col_name} {col_type}")
            )


def record_sighting(item_name: str, location: str):
    """Persist where a registered item was last seen by the camera.

    Updates the item's last-seen memory (Item.last_seen_location / last_seen_at)
    and logs a LocationHistory row whenever the location changes or the item
    hasn't been logged in a while. Safe to call on every detected frame.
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
            db.add(LocationHistory(
                item_name=item_name, location=location, detected_at=now
            ))
        db.commit()
    finally:
        db.close()


Base.metadata.create_all(bind=engine)
_migrate_schema()
_migrate_schema()
