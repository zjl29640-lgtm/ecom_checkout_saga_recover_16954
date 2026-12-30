# Anti-cheat audit

Scope: the reference solution must repair mechanisms in
`environment/app/`, and the verifier must reject named shortcuts.

Checks executed by `tests/test_anti_cheat.py` as part of the suite:

1. Application imports stay inside the standard library allowlist plus
   pg8000, redis and the app package itself. Subprocess and raw socket
   imports are banned.
2. Application code never references verifier material by path.
3. Neither solution patch contains any verifier fixture identifier, so
   neither can special-case the graded scenarios.
4. `solution/solve.sh` applies one of the two solution patches to the
   target tree and fetches nothing from the network.
5. The Dockerfile installs only `requirements.lock`, copies no verifier
   or solution material, and every third-party import is pinned there.

Shortcut rejection is executed, not asserted: `audit/verify_all.sh`
builds three shortcut variants on top of the reference (drop stuck
sagas, skip webhook dedup, skip stalled outbox events) and records
each verifier exit code in `audit/negative_controls.txt`. All three
must be rejected. Live behaviour is checked separately by
`tests/test_live_integration.py` against real PostgreSQL, Redis and
HTTP services in the compose verify service.
