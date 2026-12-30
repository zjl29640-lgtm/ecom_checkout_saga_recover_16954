"""Redis cache adapter for checkout order projections.

When REDIS_HOST is present in the environment every operation runs
against a real Redis server through the redis-py client over TCP.
The in-process fallback exists only so offline unit runs without a
cache service can still exercise the projection code paths.
"""
import json
import os
import threading
import time

from .config import load_settings

ORDER_KEY_PREFIX = "checkout:order:"
STOCK_KEY_PREFIX = "checkout:stock:"
COUPON_KEY_PREFIX = "checkout:coupon:"
ORDER_SET_KEY = "checkout:orders"
DEFAULT_TTL_SECONDS = 3600


class MemoryCache:
    """Small dict backed stand-in used only without REDIS_HOST."""

    def __init__(self):
        self.values = {}
        self.expiry = {}
        self.sets = {}
        self.lock = threading.Lock()

    def ping(self):
        return True

    def setex(self, key, ttl_seconds, value):
        with self.lock:
            self.values[key] = value
            self.expiry[key] = time.time() + ttl_seconds
        return True

    def get(self, key):
        with self.lock:
            if self.expiry.get(key, 0) < time.time():
                self.values.pop(key, None)
                return None
            return self.values.get(key)

    def delete(self, key):
        with self.lock:
            existed = key in self.values
            self.values.pop(key, None)
            self.expiry.pop(key, None)
            return 1 if existed else 0

    def sadd(self, key, member):
        with self.lock:
            bucket = self.sets.setdefault(key, set())
            before = len(bucket)
            bucket.add(member)
            return len(bucket) - before

    def close(self):
        return None


_MEMORY = MemoryCache()


def cache_configured(env=None):
    source = os.environ if env is None else env
    return bool(source.get("REDIS_HOST"))


def connect_client(env=None):
    """Return a live redis.Redis client, or the memory fallback."""
    if not cache_configured(env):
        return _MEMORY
    import redis

    settings = load_settings(env)
    return redis.Redis(
        host=settings.redis_host,
        port=settings.redis_port,
        decode_responses=True,
        socket_connect_timeout=5,
        socket_timeout=5,
    )


def _close(client):
    try:
        client.close()
    except Exception:
        pass


def ping_cache(env=None):
    client = connect_client(env)
    try:
        return bool(client.ping())
    except Exception:
        return False
    finally:
        if cache_configured(env):
            _close(client)


def cache_order(order, env=None, ttl_seconds=DEFAULT_TTL_SECONDS):
    client = connect_client(env)
    try:
        key = ORDER_KEY_PREFIX + str(order["order_id"])
        client.setex(key, ttl_seconds,
                     json.dumps(order, sort_keys=True))
        client.sadd(ORDER_SET_KEY, str(order["order_id"]))
        return key
    finally:
        if cache_configured(env):
            _close(client)


def get_cached_order(order_id, env=None):
    client = connect_client(env)
    try:
        raw = client.get(ORDER_KEY_PREFIX + str(order_id))
        if raw is None:
            return None
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8")
        return json.loads(raw)
    finally:
        if cache_configured(env):
            _close(client)


def invalidate_coupon(coupon_id, env=None):
    client = connect_client(env)
    try:
        return int(client.delete(COUPON_KEY_PREFIX + str(coupon_id)))
    finally:
        if cache_configured(env):
            _close(client)


def cache_snapshot(store, env=None, ttl_seconds=DEFAULT_TTL_SECONDS):
    """Write order and stock projections, drop spent coupon keys."""
    client = connect_client(env)
    try:
        written = 0
        for order_id in sorted(store.orders):
            order = store.orders[order_id]
            client.setex(ORDER_KEY_PREFIX + str(order_id), ttl_seconds,
                         json.dumps(order, sort_keys=True))
            client.sadd(ORDER_SET_KEY, str(order_id))
            written += 1
        for sku_id in sorted(store.skus):
            row = store.skus[sku_id]
            client.setex(STOCK_KEY_PREFIX + str(sku_id), ttl_seconds,
                         json.dumps({"sku_id": sku_id,
                                     "available": row[0],
                                     "price_cents": row[2]},
                                    sort_keys=True))
        for coupon_id in sorted(store.coupons):
            row = store.coupons[coupon_id]
            if row[1] is not None:
                client.delete(COUPON_KEY_PREFIX + str(coupon_id))
            else:
                client.setex(COUPON_KEY_PREFIX + str(coupon_id),
                             ttl_seconds,
                             json.dumps({"coupon_id": coupon_id,
                                         "discount_cents": row[0]},
                                        sort_keys=True))
        return written
    finally:
        if cache_configured(env):
            _close(client)


def cache_summary(env=None):
    settings = load_settings(env)
    return {
        "cache": settings.cache_label(),
        "configured": cache_configured(env),
        "order_set_key": ORDER_SET_KEY,
        "ttl_seconds": DEFAULT_TTL_SECONDS,
    }

