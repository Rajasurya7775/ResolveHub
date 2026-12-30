import os
from datetime import timedelta


def get_notification_retention() -> tuple[timedelta, int]:
    days = int(os.getenv("NOTIFICATION_TTL_DAYS", "3"))
    interval = int(os.getenv("NOTIFICATION_CLEANUP_INTERVAL_SECONDS", "3600"))
    if days <= 0 or interval <= 0:
        raise ValueError("Notification retention days and cleanup interval must be positive")
    return timedelta(days=days), interval


def get_redis_url() -> str:
    return os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")

def get_appwrite_s3_settings() -> dict[str, str]:
    return {
        name: os.getenv(f"APPWRITE_S3_{name}", "")
        for name in ("ENDPOINT", "REGION", "ACCESS_KEY_ID", "SECRET_ACCESS_KEY", "BUCKET")
    }
