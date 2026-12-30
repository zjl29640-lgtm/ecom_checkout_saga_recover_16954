# ecom_checkout_saga_recover_16954

Harbor task environment, version v3.0.0, category B4 fault diagnosis
and recovery, domain e-commerce transactions, expert difficulty. A
flash-sale checkout hub must be diagnosed and recovered to exact stock
and ledger parity across the offline verifier and the live deployment.
Start with `instruction.md`; clauses C1 to C8 map onto tests in
`tests/test_outputs.py`, boundary cases sit in `tests/test_edge_cases.py`,
operator module coverage sits in `tests/test_domain_modules.py`, and
clauses C9 and C10 map onto `tests/test_live_integration.py`.

The application package in `environment/app/` contains the entry point
`main.py`, the ThreadingHTTPServer surface in `http_service.py`, the
pg8000 persistence adapter, the redis-py cache adapter, the checkout,
payment callback, saga and relay modules, plus operator read models
for catalogue, accounts, coupons, orders, events, reporting,
reconciliation, search, pagination, rate limiting, metrics,
configuration, snapshots and health. Fixtures live in
`environment/fixtures/`, a shared scenario helper in
`environment/tools/`, and the single Postgres schema, index and seed
file in `db/init/001_init.sql`. Pinned drivers live in
`requirements.lock` and the license inventory in `spdx_inventory.json`.

Offline acceptance gate:

    bash tests/test.sh
    bash audit/verify_all.sh

Live acceptance gate inside the internal compose network:

    docker compose run --rm verify

The compose file defines db on postgres:16.4-alpine, cache on
redis:7.2-alpine, api serving HTTP on port 8080 with a /health probe,
solve mounting only the starting source, and verify waiting for db,
cache and api health before running the full suite with live checks.

The reference solution is `solution/reference.patch`, applied by
`bash solution/solve.sh`. An alternative implementation built around a
single-writer transaction engine is `solution/alt_impl.patch`, applied
by `ALT=1 bash solution/solve.sh`. Both scripts also accept a target
tree path argument.

Milestones M1 to M4, their dependency graph and checkpoint scripts are
under `milestones/`. Audit evidence, the mutation report, the isolated
replay report and checksums are under `audit/`.

The Dockerfile packages only `requirements.lock`, the application
source, fixtures, `db/init/` and `instruction.md`, installs the pinned
drivers with pip, and runs `python3 -B -m app.main` as a non-root user.
