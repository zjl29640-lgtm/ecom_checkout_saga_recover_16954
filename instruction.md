# Diagnose and recover the flash-sale checkout hub

You inherit a flash-sale e-commerce checkout hub in `environment/app/`.
The transaction path runs through `checkout_api.py`,
`inventory_lock.py`, `saga_orchestrator.py`, `payment_webhook.py`,
`outbox_relay.py` and `store.py`, with the lazily-importing
`db_adapter.py` for the compose deployment. Operator read models and
shared helpers sit beside them: `money.py`, `validation.py`,
`catalog.py`, `accounts.py`, `coupons.py`, `orders.py`, `events.py`,
`reporting.py`, `reconciliation.py`, `search.py`, `pagination.py`,
`rate_limit.py`, `metrics.py`, `config.py`, `serialization.py` and
`health.py`. It was hit by four
coupled faults during a sale event: oversell races, saga deadlocks and stuck
pending sagas, duplicate payment callbacks double-capturing funds, and a
stalled outbox relay. Fix the application code in place so every clause
below holds at the same time. Do not change the public function signatures
or the store data layout; the verifier imports them as they are.

## Clauses

C1. Zero oversell. With stock 10 and 32 parallel checkouts of qty 1, exactly
10 succeed, 22 fail with error code `out_of_stock`, and available quantity
ends at 0, never negative. The store exposes `race_hook`, a callable the
faulty code invokes between checking stock and decrementing it; a correct
implementation must not leave a check-then-act window for it to use;
removing the hook invocation entirely is acceptable and the verifier does
not require the hook to fire.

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

## Rules

Fix mechanisms, not symptoms: sleeping instead of locking, deleting stuck
sagas, skipping stalled events, or special-casing verifier fixture values
all fail the verifier. Application code must not use the network, read the
tests, or shell out. Keep the optional FastAPI surface in `checkout_api.py`
lazily imported so the core runs on the standard library alone.

## Local check

From the repository root:

    bash tests/test.sh
    python3 environment/fixtures/seed_data.py

Both must exit 0. The compose file describes the deployment shape: the
app service with Postgres 16 and Redis 7.2 on an internal network, with
healthchecks and SQL initialisation under `environment/db/`. The
deterministic verifier above is the acceptance gate and needs no network
and no database.
