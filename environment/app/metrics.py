"""In-process counters and latency buckets for the checkout hub.

Metrics are deliberately dependency free. The console renders the
snapshot dictionary and the compose deployment scrapes the same shape.
"""
import threading

LATENCY_BUCKETS_MS = (1, 5, 10, 25, 50, 100, 250, 1000)


class Metrics:
    def __init__(self):
        self.counters = {}
        self.latency_counts = [0] * (len(LATENCY_BUCKETS_MS) + 1)
        self.latency_total_ms = 0.0
        self.latency_samples = 0
        self.lock = threading.Lock()

    def increment(self, name, amount=1):
        with self.lock:
            self.counters[name] = self.counters.get(name, 0) + amount
            return self.counters[name]

    def counter(self, name):
        with self.lock:
            return self.counters.get(name, 0)

    def observe_latency(self, elapsed_ms):
        with self.lock:
            self.latency_total_ms += elapsed_ms
            self.latency_samples += 1
            for index, bound in enumerate(LATENCY_BUCKETS_MS):
                if elapsed_ms <= bound:
                    self.latency_counts[index] += 1
                    return
            self.latency_counts[-1] += 1

    def snapshot(self):
        with self.lock:
            average = (self.latency_total_ms / self.latency_samples
                       if self.latency_samples else 0.0)
            return {
                "counters": dict(sorted(self.counters.items())),
                "latency_buckets_ms": list(LATENCY_BUCKETS_MS),
                "latency_counts": list(self.latency_counts),
                "latency_samples": self.latency_samples,
                "latency_average_ms": round(average, 4),
            }

    def reset(self):
        with self.lock:
            self.counters.clear()
            self.latency_counts = [0] * (len(LATENCY_BUCKETS_MS) + 1)
            self.latency_total_ms = 0.0
            self.latency_samples = 0


def checkout_outcome_name(error_code):
    if error_code is None:
        return "checkout_succeeded"
    return "checkout_rejected_" + error_code


def record_checkout(metrics, error_code, elapsed_ms):
    metrics.increment(checkout_outcome_name(error_code))
    metrics.observe_latency(elapsed_ms)
