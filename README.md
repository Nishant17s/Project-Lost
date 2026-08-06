# AI Lost Item Identifier

AI-powered lost-item tracking system with a FastAPI backend and React (Vite) frontend.

The system supports:
- Item registration using reference images
- Live camera stream processing (Supervision tracking + annotators)
- Dual-model detection: YOLOv11n preferred with automatic fallback to the
  committed YOLOv8n if it fails (override via YOLO_MODEL env var)
- Adaptive matching (multi-scale features + confidence/threshold learning)
- Lost-item alerts and chat-based querying
- Last-seen location memory: the system remembers where each registered item
  was last seen by the camera (location + timestamp) and the chat can recall it
- Feedback endpoints to improve detection quality over time

## Prerequisites

- [Python 3.9+](https://www.python.org/downloads/)
- [Node.js 18+](https://nodejs.org/)

## Setup and Run

### Backend (Terminal 1)

```bash
cd backend
python -m venv venv
```

Activate virtual environment:

- Windows:
  ```bash
  venv\Scripts\activate
  ```
- macOS/Linux:
  ```bash
  source venv/bin/activate
  ```

Install dependencies and run:

```bash
pip install -r requirements.txt
python -m uvicorn main:app --reload --port 8000
```

Backend URL: `http://localhost:8000`

### Frontend (Terminal 2)

```bash
cd frontend
npm install
npm run dev
```

Frontend URL: `http://localhost:5173`

## Basic Usage

1. Open `http://localhost:5173`.
2. Register one or more items with clear reference images.
3. Start the live feed and configure camera source if needed.
4. Ask questions in chat (example: “Where is my wallet?”).
5. Use feedback actions (correct/wrong/missed) to improve matching behavior.

## Key Backend Endpoints

- `POST /register_item/` – register an item with image
- `GET /items/` – list registered items
- `DELETE /items/{item_id}` – delete item
- `POST /chat/` – query chatbot
- `GET /config/camera` / `POST /config/camera` – get/set camera source
- `POST /feedback/correct/` – record true positive
- `POST /feedback/wrong/` – record false positive
- `POST /feedback/missed/` – record false negative
- `GET /performance/` – detection performance summary
- `WS /ws` – live stream and detection/alert events

## Project Structure

- `backend/` – FastAPI API, CV engine, adaptive matcher, DB models
- `frontend/` – React UI components and Vite app

## Troubleshooting

- If `npm install` fails, verify Node.js is installed and retry.
- If camera stream fails, check camera permissions and source config.
- If frontend lint fails, ensure ESLint config exists for the frontend workspace.
