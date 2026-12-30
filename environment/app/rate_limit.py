"""Per-account token bucket used by the sale-event entry points.

The bucket smooths bursts from a single shopper account while leaving
headroom for the parallel checkout traffic the hub is built for. Time
is injected so behaviour can be exercised deterministically.
"""
import threading


class TokenBucket:
    def __init__(self, capacity, refill_per_second):
        self.capacity = float(capacity)
        self.refill = float(refill_per_second)
        self.tokens = float(capacity)
        self.updated_at = None
        self.lock = threading.Lock()

    def _refill(self, now):
        if self.updated_at is None:
            self.updated_at = now
            return
        elapsed = max(0.0, now - self.updated_at)
        self.tokens = min(self.capacity, self.tokens + elapsed * self.refill)
        self.updated_at = now

    def allow(self, now, cost=1.0):
        with self.lock:
            self._refill(now)
            if self.tokens >= cost:
                self.tokens -= cost
                return True
            return False

    def available(self, now):
        with self.lock:
            self._refill(now)
            return self.tokens

    def retry_after(self, now, cost=1.0):
        with self.lock:
            self._refill(now)
            if self.tokens >= cost:
                return 0.0
            if self.refill <= 0:
                return float("inf")
            return (cost - self.tokens) / self.refill


class AccountRateLimiter:
    def __init__(self, capacity, refill_per_second):
        self.capacity = capacity
        self.refill = refill_per_second
        self.buckets = {}
        self.lock = threading.Lock()

    def _bucket(self, account_id):
        with self.lock:
            bucket = self.buckets.get(account_id)
            if bucket is None:
                bucket = TokenBucket(self.capacity, self.refill)
                self.buckets[account_id] = bucket
            return bucket

    def allow(self, account_id, now, cost=1.0):
        return self._bucket(account_id).allow(now, cost)

    def tracked_accounts(self):
        with self.lock:
            return sorted(self.buckets)

    def reset(self, account_id=None):
        with self.lock:
            if account_id is None:
                self.buckets.clear()
            else:
                self.buckets.pop(account_id, None)
