"""End-to-end API tests (ML disabled: stub matcher, no torch/YOLO)."""

import io

from fastapi.testclient import TestClient
from PIL import Image

from conftest import BACKEND_DIR  # noqa: F401  (ensures env is set first)

from main import app
from database import SessionLocal, Item


def _make_image_bytes(color=(200, 30, 30)):
    img = Image.new("RGB", (128, 128), color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _register_and_login(client, email="user@example.com", password="password123"):
    r = client.post(
        "/auth/register",
        data={"email": email, "password": password, "full_name": "Test User"},
    )
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_root_and_health():
    with TestClient(app) as client:
        assert client.get("/").status_code == 200
        assert client.get("/health").json()["status"] == "ok"


def test_auth_flow():
    with TestClient(app) as client:
        # unauthenticated access is rejected
        assert client.get("/items/").status_code == 401

        headers = _register_and_login(client)
        me = client.get("/auth/me", headers=headers)
        assert me.status_code == 200
        assert me.json()["email"] == "user@example.com"

        # duplicate registration is rejected
        r = client.post(
            "/auth/register",
            data={"email": "user@example.com", "password": "password123"},
        )
        assert r.status_code == 409

        # bad login is rejected
        r = client.post(
            "/auth/login",
            data={"email": "user@example.com", "password": "wrongpassword"},
        )
        assert r.status_code == 401

        # weak password rejected
        r = client.post(
            "/auth/register",
            data={"email": "weak@example.com", "password": "short"},
        )
        assert r.status_code == 422


def test_item_registration_and_scoping():
    with TestClient(app) as client:
        h1 = _register_and_login(client, "alice@example.com")
        h2 = _register_and_login(client, "bob@example.com")

        # register an item
        r = client.post(
            "/register_item/",
            data={"name": "wallet"},
            files={"file": ("w.png", _make_image_bytes(), "image/png")},
            headers=h1,
        )
        assert r.status_code == 201, r.text
        item_id = r.json()["id"]

        # only the owner sees it
        assert any(i["name"] == "wallet" for i in client.get("/items/", headers=h1).json())
        assert client.get("/items/", headers=h2).json() == []

        # reference image only served to the owner
        img_url = client.get("/items/", headers=h1).json()[0]["reference_image"]
        r = client.get(img_url, headers=h1)
        assert r.status_code == 200
        r = client.get(img_url, headers=h2)
        assert r.status_code == 404

        # a user cannot delete another user's item
        assert client.delete(f"/items/{item_id}", headers=h2).status_code == 404
        assert client.delete(f"/items/{item_id}", headers=h1).status_code == 200
        assert client.get("/items/", headers=h1).json() == []


def test_item_registration_rejects_bad_files():
    with TestClient(app) as client:
        headers = _register_and_login(client, "files@example.com")
        r = client.post(
            "/register_item/",
            data={"name": "keys"},
            files={"file": ("notes.txt", b"hello not an image", "text/plain")},
            headers=headers,
        )
        assert r.status_code == 415

        r = client.post(
            "/register_item/",
            data={"name": "keys"},
            files={
                "file": (
                    "fake.png",
                    b"\x89PNG\r\n\x1a\n" + b"\x00" * 16,  # PNG magic, invalid image
                    "image/png",
                )
            },
            headers=headers,
        )
        assert r.status_code == 415


def test_duplicate_item_name_rejected():
    with TestClient(app) as client:
        headers = _register_and_login(client, "dup@example.com")
        for _ in range(2):
            r = client.post(
                "/register_item/",
                data={"name": "backpack"},
                files={"file": ("b.png", _make_image_bytes(), "image/png")},
                headers=headers,
            )
        assert r.status_code == 409


def test_chat_and_feedback():
    with TestClient(app) as client:
        headers = _register_and_login(client, "chat@example.com")
        client.post(
            "/register_item/",
            data={"name": "wallet"},
            files={"file": ("w.png", _make_image_bytes(), "image/png")},
            headers=headers,
        )

        r = client.post("/chat/", data={"query": "where is my wallet"}, headers=headers)
        assert r.status_code == 200
        assert "wallet" in r.json()["response"]

        r = client.post("/chat/", data={"query": "where is my unicorn"}, headers=headers)
        assert "couldn't find" in r.json()["response"]

        for endpoint in ("correct", "wrong", "missed"):
            r = client.post(
                f"/feedback/{endpoint}/",
                data={"item_name": "wallet"},
                headers=headers,
            )
            assert r.status_code == 200, r.text

        r = client.post(
            "/feedback/correct/",
            data={"item_name": "nonexistent"},
            headers=headers,
        )
        assert r.status_code == 404

        r = client.get("/performance/", headers=headers)
        assert r.status_code == 200
        assert "global" in r.json()


def test_camera_config():
    with TestClient(app) as client:
        headers = _register_and_login(client, "cam@example.com")
        r = client.post("/config/camera", data={"source": "0"}, headers=headers)
        assert r.status_code == 200
        assert client.get("/config/camera", headers=headers).json()["source"] == 0

        r = client.post(
            "/config/camera",
            data={"source": "rtsp://example.com/stream"},
            headers=headers,
        )
        assert r.status_code == 200

        r = client.post(
            "/config/camera", data={"source": "not a url"}, headers=headers
        )
        assert r.status_code == 422


def test_startup_reload_of_items():
    """Items registered before a restart are reloaded into the engine."""
    with TestClient(app) as client:
        headers = _register_and_login(client, "reload@example.com")
        client.post(
            "/register_item/",
            data={"name": "scarf"},
            files={"file": ("s.png", _make_image_bytes((20, 120, 200)), "image/png")},
            headers=headers,
        )

    # "restart": a fresh app instance reloads persisted items on startup
    import state as app_state

    with TestClient(app) as client:
        assert any(
            info["name"] == "scarf" for info in app_state.cv_engine.registered_items.values()
        )
        headers = client.post(
            "/auth/login",
            data={"email": "reload@example.com", "password": "password123"},
        ).json()
        headers = {"Authorization": f"Bearer {headers['access_token']}"}
        r = client.post("/chat/", data={"query": "where is my scarf"}, headers=headers)
        assert r.status_code == 200
