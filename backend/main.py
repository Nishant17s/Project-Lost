"""FastAPI application entrypoint.

Responsibilities kept deliberately thin: app wiring, startup (reload
persisted items into the CV engine), shutdown (stop stream workers), and the
WebSocket bridge between the StreamManager and browser clients. All request
handling lives in routers/.
"""

import asyncio
import logging
import os

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from config import settings
from cv_engine import CVEngine
from database import SessionLocal, Item
from security import decode_token
import state
from streaming import StreamManager
from routers import auth, chat, items, system

logging.basicConfig(
    level=os.environ.get("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("lostitem.main")


def create_app() -> FastAPI:
    app = FastAPI(title="AI Lost Item Identifier", version="2.0.0")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(auth.router)
    app.include_router(items.router)
    app.include_router(chat.router)
    app.include_router(system.router)

    # Bind the singletons the routers use.
    state.cv_engine = CVEngine()
    state.stream_manager = StreamManager(state.cv_engine)

    @app.on_event("startup")
    async def on_startup():
        """Re-register every persisted item with the CV engine so state
        survives restarts, and restore learned matcher state."""
        db = SessionLocal()
        reloaded = 0
        try:
            for item in db.query(Item).all():
                try:
                    if os.path.exists(item.reference_image_path):
                        state.cv_engine.register_object(
                            item.reference_image_path,
                            item.name,
                            owner_id=item.owner_id,
                        )
                        reloaded += 1
                    else:
                        logger.warning(
                            "Reference image missing for item %s (%s)",
                            item.name, item.reference_image_path,
                        )
                except Exception:
                    logger.exception(
                        "Failed to reload item %s into CV engine", item.name
                    )
        finally:
            db.close()
        logger.info("Startup complete: %d items reloaded into the CV engine", reloaded)

    @app.on_event("shutdown")
    async def on_shutdown():
        if state.stream_manager is not None:
            state.stream_manager.stop_all()
        logger.info("Shutdown complete")

    @app.get("/")
    async def root():
        return {
            "message": "AI Lost Item Identifier Backend is Running",
            "version": "2.0.0",
        }

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    @app.websocket("/ws")
    async def websocket_endpoint(websocket: WebSocket):
        # Auth via query param (browsers cannot set WS headers)
        token = websocket.query_params.get("token")
        try:
            user_id = int(decode_token(token)["sub"]) if token else None
        except Exception:
            user_id = None
        if user_id is None:
            await websocket.close(code=4401)
            return

        await websocket.accept()
        from state import stream_manager as sm, get_camera_source

        sub_id = None
        source = None
        pump_task = None
        stop_evt = None
        try:
            while True:
                data = await websocket.receive_text()

                if data == "start_stream" and sub_id is None:
                    source = get_camera_source()
                    loop = asyncio.get_running_loop()
                    sub_id, queue = sm.subscribe(source, loop, user_id)
                    stop_evt = asyncio.Event()

                    async def pump(q=queue, stop=stop_evt):
                        while not stop.is_set():
                            msg = await q.get()
                            await websocket.send_json(msg)

                    pump_task = asyncio.create_task(pump())

                elif data == "stop_stream" and sub_id is not None:
                    stop_evt.set()
                    pump_task.cancel()
                    sm.unsubscribe(source, sub_id)
                    sub_id, pump_task, stop_evt = None, None, None

                else:
                    await websocket.send_text(f"Message received: {data}")
        except WebSocketDisconnect:
            pass
        except Exception:
            logger.exception("WebSocket error")
        finally:
            if sub_id is not None and source is not None:
                if stop_evt is not None:
                    stop_evt.set()
                if pump_task is not None:
                    pump_task.cancel()
                sm.unsubscribe(source, sub_id)

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=False)
