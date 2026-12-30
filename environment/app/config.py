"""Runtime settings for the compose deployment and local runs.

Values come from the process environment with defaults that match the
docker-compose service names, so the same image runs in both places.
"""
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    pg_host: str = "db"
    pg_port: int = 5432
    pg_database: str = "checkout"
    pg_user: str = "checkout"
    pg_password: str = "checkout"
    redis_host: str = "cache"
    redis_port: int = 6379
    http_port: int = 8000
    relay_batch_size: int = 200
    sale_event_name: str = "flash-sale"

    def database_label(self):
        return "%s@%s:%d/%s" % (
            self.pg_user, self.pg_host, self.pg_port, self.pg_database)

    def cache_label(self):
        return "%s:%d" % (self.redis_host, self.redis_port)


def _int_from(env, name, fallback):
    raw = env.get(name)
    if raw is None or raw == "":
        return fallback
    try:
        return int(raw)
    except ValueError:
        return fallback


def load_settings(env=None):
    source = os.environ if env is None else env
    return Settings(
        pg_host=source.get("PGHOST", "db"),
        pg_port=_int_from(source, "PGPORT", 5432),
        pg_database=source.get("PGDATABASE", "checkout"),
        pg_user=source.get("PGUSER", "checkout"),
        pg_password=source.get("PGPASSWORD", "checkout"),
        redis_host=source.get("REDIS_HOST", "cache"),
        redis_port=_int_from(source, "REDIS_PORT", 6379),
        http_port=_int_from(source, "HTTP_PORT", 8000),
        relay_batch_size=_int_from(source, "RELAY_BATCH_SIZE", 200),
        sale_event_name=source.get("SALE_EVENT_NAME", "flash-sale"),
    )


def public_summary(settings):
    return {
        "database": settings.database_label(),
        "cache": settings.cache_label(),
        "http_port": settings.http_port,
        "relay_batch_size": settings.relay_batch_size,
        "sale_event_name": settings.sale_event_name,
    }
