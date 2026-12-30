# Diagnose and recover the flash-sale checkout hub

You inherit a flash-sale e-commerce checkout hub in `environment/app/`,
version v3.0.0. The entry point is `main.py`. It wires every module in
the package, seeds the demonstration catalogue, builds injected HTTP
callbacks from the live domain modules, and serves real TCP traffic
through `http_service.py` on a ThreadingHTTPServer. Persistence runs
through `db_adapter.py` with the pg8000 DB-API driver against
PostgreSQL 16.4 when PGHOST is set, and through `cache_adapter.py`
with the redis-py client against Redis 7.2 when REDIS_HOST is set.
The transaction path runs through `checkout_api.py`,
`inventory_lock.py`, `saga_orchestrator.py`, `payment_webhook.py`,
`outbox_relay.py` and `store.py`. Operator read models and shared
helpers sit beside them: `money.py`, `validation.py`, `catalog.py`,
`accounts.py`, `coupons.py`, `orders.py`, `events.py`, `reporting.py`,
`reconciliation.py`, `search.py`, `pagination.py`, `rate_limit.py`,
`metrics.py`, `config.py`, `serialization.py` and `health.py`. Fix the
application code in place so every clause below holds at the same
time. Do not change the public function signatures or the store data
layout; the verifier imports them as they are.

## Clauses

C1. Zero oversell. With stock 10 and 32 parallel checkouts of qty 1, exactly
10 succeed, 22 fail with error code `out_of_stock`, and available quantity
ends at 0, never negative. The store exposes `race_hook`, a callable
invoked between checking stock and decrementing it in the starting
code; a correct implementation must not leave a check-then-act window
for it to use, and removing the hook invocation entirely is acceptable.

C2. Deterministic lock order. Any path touching several resources acquires
them in the order sku, then coupon, then account, ties broken by identifier.
`inventory_lock.ordered_keys` returns that order, and `store.lock_trace`
records acquisitions in the order they happened, including acquisitions
for checkouts that later fail validation. Identifiers are strings and ties
break by string order.

C3. Atomic checkout. A checkout that fails for any reason (`out_of_stock`,
`insufficient_funds`, `coupon_unavailable`, `bad_qty`, `duplicate_order`,
`not_found`) mutates nothing: stock, wallet, coupon and orders are exactly
as before the call (`lock_trace` is exempt, since C2 requires recording
acquisitions). When several failures apply, precedence is
`duplicate_order`, `not_found`, `bad_qty`, `out_of_stock`,
`coupon_unavailable`, then `insufficient_funds`. A coupon discounts at most one order, total is
`max(0, price * qty - discount)`, and the wallet is debited by that total.

C4. Exact saga compensation. `saga_orchestrator.recover_stuck(store)` finds
sagas in state `pending`, restores the order quantity to stock, refunds the
order total to the wallet, releases the coupon, marks the order and saga
`compensated`, appends an outbox event, and returns how many sagas it
recovered. Running it again returns 0 and changes nothing. Dropping a stuck
saga without restoring balances is a failure, not a recovery. A pending
saga whose order row is missing is marked `compensated`, counted, and
appends no event.

C5. Idempotent payment callbacks. `payment_webhook.handle_webhook` captures
funds once per `provider_tx_id`. A replay returns status `duplicate` with
http 200 and captures nothing. A first delivery with the wrong amount fails
with `amount_mismatch` and records no payment. The duplicate check wins
over amount and order checks on a replay. A distinct `provider_tx_id` is a
distinct capture and must still match the order total.

C6. Lossless outbox relay. `outbox_relay.relay(store, sink)` verifies the
SHA-256 hash chain, then delivers every unrelayed event to `sink` in
ascending `seq` order, including events flagged `stalled`, exactly once. A
second relay delivers an empty list. A tampered chain raises
`chain_broken` and delivers nothing. `sink` is a list that receives the
delivered sequence numbers as integers, `relay` returns that same list of
sequence numbers for this call, and delivered events have `stalled`
cleared and `relayed` set.

C7. Seed parity. `environment/fixtures/seed_data.py` with seed 816954 builds
120 SKUs, 400 accounts, 200 coupons and 3600 historical outbox events whose
hash chain verifies, and two builds produce identical snapshot hashes.

C8. Ledger parity. After any mix of checkouts, webhook captures, saga
compensation and relay, wallet debits equal the sum of non-compensated order
totals, stock equals initial minus sold plus compensated quantities, relayed
sequence numbers are contiguous from 1, and the hash chain still verifies.

C9. Live persistence. When PGHOST is set, every successful seed,
checkout, webhook, recovery and relay writes the store snapshot to
PostgreSQL through pg8000 in one transaction, and the rows in the
skus, accounts, coupons, orders, sagas, payments and outbox tables
match the in-memory state. When REDIS_HOST is set, the same operations
write order and stock projections to Redis with a positive TTL, add
order identifiers to the checkout orders set, and delete spent coupon
keys. Connections close in finally blocks. The single schema file is
`db/init/001_init.sql` and it executes cleanly on PostgreSQL 16.4.

C10. HTTP behaviour. The api service listens on port 8080 and exposes
GET /health, GET /ready, GET /report, GET /state, POST /seed,
POST /checkout, POST /webhook, POST /recover, POST /relay,
POST /admin/saga-pending and POST /admin/outbox-stall. The health
endpoint reports ok only when the hash chain verifies and, when
configured, a Postgres SELECT 1 and a Redis PING both succeed. Domain
rejections return HTTP 400 with a stable error code. The endpoints
execute the same domain modules as the offline verifier through
callbacks injected by the entry point.

## Rules

Fix mechanisms, not symptoms: sleeping instead of locking, deleting stuck
sagas, skipping stalled events, or special-casing verifier fixture values
all fail the verifier. Application code must not read verifier material,
shell out, or open network connections other than the configured
Postgres and Redis services and its own HTTP listener. Dependencies are
pinned in `requirements.lock`: pg8000 1.31.2 and redis 5.2.1 with their
transitive set, all permissively licensed as listed in
`spdx_inventory.json`.

## Deployment shape

The compose file defines five services on one internal bridge network.
The db service runs postgres:16.4-alpine with a pg_isready healthcheck
and mounts `db/init/` as its initialisation directory. The cache
service runs redis:7.2-alpine with a redis-cli ping healthcheck. The
api service builds the Dockerfile, waits for db and cache health, and
serves port 8080 with its own /health probe. The solve service mounts
only the starting application source and fixtures. The verify service
waits for db, cache and api health, sets PGHOST, REDIS_HOST,
API_BASE_URL and REQUIRE_LIVE_INFRA, and runs the full suite including
the live integration checks against the real database, cache and HTTP
service.

## Local check

From the repository root:

    bash tests/test.sh
    python3 -B environment/fixtures/seed_data.py
    docker compose run --rm verify

The first two commands run the offline suite and the seed parity check.
The compose command runs the same suite plus the live integration
checks inside the internal network. All must exit 0 on a correct
implementation.
