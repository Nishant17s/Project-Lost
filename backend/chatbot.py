"""Chatbot: natural-language queries over item state and history."""

import datetime
import logging
import time

from sqlalchemy import desc
from sqlalchemy.orm import Session

from database import Event, Item

logger = logging.getLogger("lostitem.chat")


class Chatbot:
    def __init__(self, db: Session, cv_engine=None, owner_id=None):
        self.db = db
        self.cv_engine = cv_engine
        self.owner_id = owner_id

    def _my_items(self):
        q = self.db.query(Item)
        if self.owner_id is not None:
            q = q.filter(Item.owner_id == self.owner_id)
        return q.all()

    def process_query(self, query: str):
        logger.info("Query: '%s'", query)
        query = query.lower()

        if "register" in query or "add item" in query:
            return (
                "To register a new item, click on the 'Register Item' button in the "
                "sidebar. You'll need to upload a clear image of the object."
            )

        if "help" in query or "commands" in query:
            return (
                "I can help you find lost items. Try asking: 'Where is my wallet?', "
                "'Find my keys', or 'How do I register an item?'"
            )

        if "status" in query:
            if self.cv_engine is not None:
                return "System is online and monitoring. Camera is active."
            return "System is online. Start the live feed to begin monitoring."

        if "where is" in query or "find my" in query:
            found_item = None
            for item in self._my_items():
                if item.name.lower() in query:
                    found_item = item
                    break

            if not found_item:
                return (
                    "I couldn't find that item in your registered items. "
                    "Please register it first."
                )

            # 1. Real-time tracking (engine keys are owner-scoped)
            if self.cv_engine is not None:
                key = self.cv_engine.item_key(self.owner_id, found_item.name)
                info = self.cv_engine.get_tracking_info(key)
                if info:
                    status = info["status"]
                    time_diff = time.time() - info["last_seen"]
                    last_location = info.get("last_location", "unknown location")
                    if status == "VISIBLE" or time_diff < 5.0:
                        return (
                            f"I can see your {found_item.name} right now! "
                            f"It is {_pretty_location(last_location)}."
                        )
                    return (
                        f"I last saw your {found_item.name} {time_diff:.0f} seconds "
                        f"ago at {_pretty_location(last_location)}."
                    )

            # 2. Persisted location memory (survives restarts)
            if found_item.last_seen_at is not None:
                location = _pretty_location(found_item.last_seen_location)
                when = _humanize_time(found_item.last_seen_at)
                return (
                    f"I last saw your {found_item.name} {location} {when}."
                )

            # 3. Fallback to DB events
            last_event = (
                self.db.query(Event)
                .filter(Event.item_id == found_item.id)
                .order_by(desc(Event.timestamp))
                .first()
            )
            if last_event:
                return (
                    f"Your {found_item.name} was last seen at "
                    f"{last_event.timestamp}. Event: {last_event.event_type}."
                )
            return (
                f"I know about your {found_item.name}, but I haven't seen it recently."
            )

        return (
            "I'm not sure how to help with that. Try asking 'Where is my wallet?' "
            "or type 'help' for more options."
        )


def _pretty_location(location):
    """Turn raw detection locations ('on/in dining table', 'visible') into
    natural phrasing for chat replies."""
    loc = (location or "").strip()
    if not loc or loc == "visible":
        return "in the camera view"
    if loc.startswith("on/in "):
        return "on the " + loc[len("on/in "):]
    return "at " + loc


def _humanize_time(dt):
    """Return a short relative description of *dt* (e.g. 'just now',
    '3 minutes ago', '2 hours ago', '4 days ago')."""
    if dt.tzinfo is not None:
        now = datetime.datetime.now(datetime.timezone.utc)
        dt = dt.astimezone(datetime.timezone.utc)
    else:
        now = datetime.datetime.utcnow()
    seconds = (now - dt).total_seconds()
    if seconds < 60:
        return "just now"
    minutes = int(seconds // 60)
    if minutes < 60:
        return f"{minutes} minute{'s' if minutes != 1 else ''} ago"
    hours = int(minutes // 60)
    if hours < 24:
        return f"{hours} hour{'s' if hours != 1 else ''} ago"
    days = int(hours // 24)
    return f"{days} day{'s' if days != 1 else ''} ago"
