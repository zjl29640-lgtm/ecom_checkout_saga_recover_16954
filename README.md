# ecom_checkout_saga_recover_16954

Harbor task environment, category B4 fault diagnosis and recovery, domain
e-commerce transactions, expert difficulty. A flash-sale checkout hub hit
by oversell races, stuck sagas, duplicate payment callbacks and a stalled
outbox relay must be diagnosed and recovered to exact stock and ledger
parity. Start with `instruction.md`; clauses C1 to C8 map one to one onto
tests in `tests/test_outputs.py`.

Offline acceptance gate, standard library only:

    python3 -m unittest discover -s tests -v
    bash audit/verify_all.sh

The reference solution lives in `solution/reference/app/` and is applied by
`solution/solve.sh`. An alternative implementation with a different locking
mechanism lives in `solution/alt_impl/app/` and passes the same verifier.
Milestones M1 to M4, their dependency graph and replayable checkpoints are
under `milestones/`. Audit evidence, mutation report, model trial record
and checksums are under `audit/`.

The Dockerfile and docker-compose.yml describe the two-container deployment
(app plus Postgres 16 on an internal network). They were checked statically
for dependency alignment; the deterministic verifier above is what was
executed in the sandbox, and no docker run is claimed.
