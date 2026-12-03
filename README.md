# AI Lost Item Identifier

AI-powered lost-item tracking system with a FastAPI backend and React (Vite) frontend.

The system supports:
- Multi-user accounts with JWT authentication (bcrypt password hashing)
- Item registration using reference images (validated uploads, per-user scoping)
- Live camera stream processing (Supervision tracking + annotators) run on a
  background worker thread shared across clients
- Dual-model detection: YOLOv11n preferred with automatic fallback to the
  committed YOLOv8n (override via `YOLO_MODEL` env var)
- Adaptive matching (multi-scale features + confidence/threshold learning),
  with all learned state persisted to the database so it survives restarts
- Lost-item alerts and chat-based querying ("Where is my wallet?")
- Last-seen location memory, persisted and restored across restarts
- Feedback endpoints to improve detection quality over time
- Rate-limited auth, restrictive CORS, and owner-only access to items/images
- One-command Docker Compose deployment and CI (GitHub Actions)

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

> Set `LOSTITEM_DISABLE_ML=1` to run the API without torch/YOLO (uses a
> stub matcher; useful for development and CI).

### Frontend (Terminal 2)

```bash
cd frontend
npm install
npm run dev
```

Frontend URL: `http://localhost:5173`

### Configuration

Copy `backend/.env.example` to `backend/.env` and set at minimum
`LOSTITEM_JWT_SECRET` (generate with
`python -c "import secrets; print(secrets.token_urlsafe(48))"`).
See the file for all options (CORS origins, DB URL, upload limits, model).

### Running the tests

```bash
cd backend
pip install -r requirements.txt
python -m pytest tests -q
```

## Basic Usage

1. Open `http://localhost:5173`.
2. Register an account (email + password, 8+ characters) and sign in.
3. Register one or more items with clear reference images.
4. Start the live feed and configure camera source if needed.
5. Ask questions in chat (example: "Where is my wallet?").
6. Use feedback actions (correct/wrong/missed) to improve matching behavior.

## Key Backend Endpoints

All endpoints except `/`, `/health`, and `/auth/*` require a Bearer token.

- `POST /auth/register` – create an account
- `POST /auth/login` – obtain a JWT
- `GET /auth/me` – current user
- `POST /register_item/` – register an item with image
- `GET /items/` – list the current user's items
- `DELETE /items/{item_id}` – delete an item (owner only)
- `GET /items/{item_id}/history` – location history
- `GET /items/image/{filename}` – reference image (owner only)
- `POST /chat/` – query chatbot
- `GET /config/camera` / `POST /config/camera` – get/set camera source
- `POST /feedback/correct/` – record true positive
- `POST /feedback/wrong/` – record false positive
- `POST /feedback/missed/` – record false negative
- `GET /performance/` – detection performance summary
- `WS /ws?token=...` – live stream and detection/alert events
  (send `start_stream` / `stop_stream`)

## Deployment

```bash
# generate a secret
export LOSTITEM_JWT_SECRET=$(python -c "import secrets; print(secrets.token_urlsafe(48))")
docker compose up -d --build
```

The frontend is served by nginx at `http://localhost:8080` and proxies API
calls to the backend. Data persists in Docker volumes.

## Project Structure

- `backend/` – FastAPI app factory, routers, CV engine, adaptive matcher,
  stream manager, security, DB models, tests
- `backend/routers/` – auth, items, chat, system (config/feedback/performance)
- `frontend/` – React UI components and Vite app
- `.github/workflows/ci.yml` – backend tests (ML-off) + frontend build

## Troubleshooting

- If `npm install` fails, verify Node.js is installed and retry.
- If camera stream fails, check camera permissions and source config.
- If the stream lags, lower the target FPS (`stream_target_fps` in
  `backend/config.py`) or the JPEG quality.
