from fastapi import FastAPI, WebSocket, UploadFile, File, Form, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
import shutil
import os
import base64
import cv2
import asyncio
import json

from database import SessionLocal, engine, Item, Event, record_sighting
from cv_engine import CVEngine
from chatbot import Chatbot

# Create DB tables
# Base.metadata.create_all(bind=engine) # Already done in database.py

from fastapi.staticfiles import StaticFiles

app = FastAPI(title="AI Lost Item Identifier")

# Mount reference images directory
os.makedirs("reference_images", exist_ok=True)
app.mount("/images", StaticFiles(directory="reference_images"), name="images")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Dependency
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# Initialize CV Engine
cv_engine = CVEngine()

@app.get("/")
async def root():
    return {"message": "AI Lost Item Identifier Backend is Running"}

@app.post("/register_item/")
async def register_item(name: str = Form(...), file: UploadFile = File(...), db: Session = Depends(get_db)):
    # Use a cleaner path, relative to the backend directory
    import uuid
    # Ensure the directory exists
    os.makedirs("reference_images", exist_ok=True)
    
    # Generate a unique filename to prevent overwriting
    unique_filename = f"{uuid.uuid4()}_{file.filename}"
    file_location = f"reference_images/{unique_filename}"
    
    with open(file_location, "wb+") as buffer:
        shutil.copyfileobj(file.file, buffer)
        
    # Extract features (Placeholder for now)
    # features = cv_engine.extract_features(file_location)
    
    new_item = Item(name=name, reference_image_path=file_location)
    db.add(new_item)
    db.commit()
    db.refresh(new_item)
    
    # Register with CV engine
    try:
        cv_engine.register_object(file_location, name)
    except Exception as e:
        print(f"Error registering object with CV Engine: {e}")
        # We don't fail the request, but log the error
    
    return {"message": f"Item {name} registered successfully", "id": new_item.id}

@app.get("/items/")
async def get_items(db: Session = Depends(get_db)):
    items = db.query(Item).all()
    return items

@app.delete("/items/{item_id}")
async def delete_item(item_id: int, db: Session = Depends(get_db)):
    item = db.query(Item).filter(Item.id == item_id).first()
    if not item:
        return JSONResponse(status_code=404, content={"message": "Item not found"})
    
    # Remove from CV Engine
    cv_engine.remove_object(item.name)
    
    # Remove file
    try:
        if os.path.exists(item.reference_image_path):
            os.remove(item.reference_image_path)
    except Exception as e:
        print(f"Error deleting file: {e}")

    # Remove from DB
    db.delete(item)
    db.commit()
    
    return {"message": f"Item {item.name} deleted successfully"}

@app.post("/chat/")
async def chat(query: str = Form(...), db: Session = Depends(get_db)):
    print(f"Received chat query: {query}")
    try:
        chatbot = Chatbot(db, cv_engine)
        response = chatbot.process_query(query)
        print(f"Chat response: {response}")
        return {"response": response}
    except Exception as e:
        print(f"Error in chat endpoint: {e}")
        return JSONResponse(status_code=500, content={"message": str(e)})

# Global camera config
camera_source = 0 # Default to webcam 0

@app.get("/config/camera")
async def get_camera_config():
    return {"source": camera_source}

@app.post("/config/camera")
async def config_camera(source: str = Form(...)):
    global camera_source
    # Try to convert to int if it's a number (for webcam index)
    try:
        camera_source = int(source)
    except ValueError:
        camera_source = source # Keep as string for RTSP URL
        
    return {"message": f"Camera source updated to {camera_source}"}

@app.post("/feedback/correct/")
async def feedback_correct(item_name: str = Form(...)):
    """Confirm that the last detection of *item_name* was correct (TP)."""
    cv_engine.feedback_correct_match(item_name)
    return {"message": f"Recorded correct match for '{item_name}'"}

@app.post("/feedback/wrong/")
async def feedback_wrong(item_name: str = Form(...)):
    """Reject the last detection of *item_name* as incorrect (FP)."""
    cv_engine.feedback_wrong_match(item_name)
    return {"message": f"Recorded wrong match for '{item_name}'"}

@app.post("/feedback/missed/")
async def feedback_missed(item_name: str = Form(...)):
    """Report that *item_name* was present but not detected (FN)."""
    cv_engine.feedback_missed_item(item_name)
    return {"message": f"Recorded missed detection for '{item_name}'"}

@app.get("/performance/")
async def get_performance():
    """Return precision/recall/F1 metrics for all registered items."""
    return cv_engine.get_performance_summary()

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    try:
        while True:
            # In a real app, we might receive frames here or just send alerts
            # For this demo, we'll simulate sending alerts or status updates
            data = await websocket.receive_text()
            
            if data == "start_stream":
                # Use configured camera source
                print(f"Starting stream with source: {camera_source}")
                cap = cv2.VideoCapture(camera_source) 
                
                if not cap.isOpened():
                    print(f"Failed to open camera source: {camera_source}")
                    await websocket.send_json({"type": "error", "message": "Failed to open camera"})
                    break

                while cap.isOpened():
                    ret, frame = cap.read()
                    if not ret:
                        print("Failed to read frame")
                        break
                    
                    # Optimization: Resize frame to reduce bandwidth/lag
                    # Max width 640px
                    height, width = frame.shape[:2]
                    if width > 640:
                        scale = 640 / width
                        new_height = int(height * scale)
                        frame = cv2.resize(frame, (640, new_height))

                    # Process frame
                    detections, processed_frame = cv_engine.process_frame(frame)
                    
                    # Update tracking state for chatbot
                    alerts = cv_engine.check_lost_items(detections)
                    if alerts:
                        await websocket.send_json({"type": "alert", "data": alerts})

                    # Remember where each matched item was last seen (persisted)
                    for det in detections:
                        if det["matched"]:
                            record_sighting(det["name"], det["location"])
                    
                    # Encode frame to JPEG with reduced quality
                    encode_param = [int(cv2.IMWRITE_JPEG_QUALITY), 70]
                    _, buffer = cv2.imencode('.jpg', processed_frame, encode_param)
                    frame_base64 = base64.b64encode(buffer).decode('utf-8')
                    
                    # Send detections AND image
                    await websocket.send_json({
                        "type": "frame", 
                        "data": detections,
                        "image": frame_base64
                    })
                    
                    await asyncio.sleep(0.03) # Limit FPS (~30fps)
                    
                    # Check if client is still connected (basic check)
                    # In a real loop, we'd handle disconnects more gracefully
                    
                cap.release()
            else:
                await websocket.send_text(f"Message received: {data}")
    except Exception as e:
        print(f"WebSocket error: {e}")
    finally:
        await websocket.close()
