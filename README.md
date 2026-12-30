# ecom_checkout_saga_recover_16954

Harbor task environment, category B4 fault diagnosis and recovery, domain
e-commerce transactions, expert difficulty. A flash-sale checkout hub hit
by oversell races, stuck sagas, duplicate payment callbacks and a stalled
outbox relay must be diagnosed and recovered to exact stock and ledger
parity. Start with `instruction.md`; clauses C1 to C8 map onto tests in
`tests/test_outputs.py`, with boundary cases in `tests/test_edge_cases.py`
and operator module coverage in `tests/test_domain_modules.py`.

The application package in `environment/app/` contains the checkout,
payment callback, saga and relay modules plus operator read models for
catalogue, accounts, coupons, orders, events, reporting, reconciliation,
search, pagination, rate limiting, metrics, configuration, snapshots and
health. Fixtures live in `environment/fixtures/`, a shared scenario helper
in `environment/tools/`, and the Postgres schema, indexes and seed rows in
`environment/db/`.

Offline acceptance gate, standard library only:

    bash tests/test.sh
    bash audit/verify_all.sh

The reference solution is `solution/reference.patch`, applied by
`bash solution/solve.sh`. An alternative implementation built around a
single-writer transaction engine is `solution/alt_impl.patch`, applied by
`ALT=1 bash solution/solve.sh`. Both scripts also accept a target tree
path argument. Changed-file snapshots of the two implementations are kept
under `solution/reference/app/` and `solution/alt_impl/app/`.

Milestones M1 to M4, their dependency graph, checkpoint scripts and the
recorded trace are under `milestones/`. Audit evidence, the mutation
report, the isolated replay report and checksums are under `audit/`.

The Dockerfile packages the application, fixtures, tools, database files
and `instruction.md`. The compose file describes the app service with
Postgres 16 and Redis 7.2 on an internal network, with healthchecks and
SQL initialisation scripts. Compose was checked statically for dependency
alignment; the deterministic verifier above is what was executed in the
sandbox, and no docker run is claimed.
