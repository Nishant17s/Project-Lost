import datetime
import time

from sqlalchemy.orm import Session
from database import Event, Item
from sqlalchemy import desc

class Chatbot:
    def __init__(self, db: Session, cv_engine=None):
        self.db = db
        self.cv_engine = cv_engine

    def process_query(self, query: str):
        print(f"Processing query: '{query}'")
        query = query.lower()
        
        if "register" in query or "add item" in query:
            return "To register a new item, click on the 'Register Item' button in the sidebar. You'll need to upload a clear image of the object."
            
        if "help" in query or "commands" in query:
            return "I can help you find lost items. Try asking: 'Where is my wallet?', 'Find my keys', or 'How do I register an item?'"
            
        if "status" in query:
            return "System is online and monitoring. Camera is active."

        if "where is" in query or "find my" in query:
            print("Intent: Find Item")
            items = self.db.query(Item).all()
            print(f"Registered items in DB: {[i.name for i in items]}")
            
            found_item = None
            for item in items:
                # Check if item name is in query
                if item.name.lower() in query:
                    found_item = item
                    break
            
            if found_item:
                print(f"Found item in query: {found_item.name}")
                
                # 1. Check real-time tracking from CV Engine
                if self.cv_engine:
                    print(f"Tracked objects: {list(self.cv_engine.tracked_objects.keys())}")
                    if found_item.name in self.cv_engine.tracked_objects:
                        info = self.cv_engine.tracked_objects[found_item.name]
                        status = info["status"]
                        last_seen = info["last_seen"]
                        time_diff = time.time() - last_seen
                        last_location = info.get("last_location", "unknown location")
                        
                        if status == "VISIBLE" or time_diff < 5.0:
                            return f"I can see your {found_item.name} right now! It is {last_location}."
                        else:
                            return f"I last saw your {found_item.name} {time_diff:.0f} seconds ago at {last_location}."
                    else:
                        print(f"Item {found_item.name} not in tracked objects.")
                else:
                    print("CV Engine not available.")

                # 2. Persisted location memory (survives restarts)
                if found_item.last_seen_at is not None:
                    location = _pretty_location(found_item.last_seen_location)
                    when = _humanize_time(found_item.last_seen_at)
                    return f"I last saw your {found_item.name} {location} {when}."

                # 3. Fallback to DB events
                last_event = self.db.query(Event).filter(Event.item_id == found_item.id).order_by(desc(Event.timestamp)).first()
                if last_event:
                    return f"Your {found_item.name} was last seen at {last_event.timestamp}. Event: {last_event.event_type}."
                else:
                    return f"I know about your {found_item.name}, but I haven't seen it recently."
            else:
                print("Item not found in registered items.")
                return "I couldn't find that item in your registered items. Please register it first."
        
        print("Intent: Unknown")
        return "I'm not sure how to help with that. Try asking 'Where is my wallet?' or type 'help' for more options."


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
    seconds = (datetime.datetime.utcnow() - dt).total_seconds()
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
