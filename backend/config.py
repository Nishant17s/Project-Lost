"""Central application configuration, loaded from environment variables."""

import os


def _bool(name: str, default: bool = False) -> bool:
    return os.environ.get(name, str(default)).lower() in ("1", "true", "yes")


class Settings:
    """Environment-driven settings with safe defaults for local dev."""

    def __init__(self) -> None:
        # Database
        self.database_url: str = os.environ.get(
            "LOSTITEM_DB_URL", "sqlite:///./lost_items.db"
        )

        # Auth
        self.jwt_secret: str = os.environ.get(
            "LOSTITEM_JWT_SECRET",
            "dev-insecure-secret-change-me-in-production",
        )
        self.jwt_algorithm: str = "HS256"
        self.access_token_expire_minutes: int = int(
            os.environ.get("LOSTITEM_TOKEN_EXPIRE_MINUTES", "720")
        )

        # CORS: comma-separated list of allowed origins
        raw_origins = os.environ.get(
            "LOSTITEM_ALLOWED_ORIGINS", "http://localhost:5173"
        )
        self.allowed_origins: list = [
            o.strip() for o in raw_origins.split(",") if o.strip()
        ]

        # Uploads
        self.max_upload_bytes: int = int(
            os.environ.get("LOSTITEM_MAX_UPLOAD_MB", "10")
        ) * 1024 * 1024

        # ML: when disabled, a lightweight stub matcher is used so the API
        # can be tested/developed without torch/YOLO downloads.
        self.disable_ml: bool = _bool("LOSTITEM_DISABLE_ML", False)
        self.yolo_model: str = os.environ.get("YOLO_MODEL", "yolo11n.pt")

        # Stream
        self.stream_max_width: int = 640
        self.stream_jpeg_quality: int = 70
        self.stream_target_fps: int = 15

        # Auth rate limiting (requests per minute per IP, in-memory)
        self.auth_rate_limit_per_minute: int = int(
            os.environ.get("LOSTITEM_AUTH_RATE_LIMIT", "10")
        )


settings = Settings()
