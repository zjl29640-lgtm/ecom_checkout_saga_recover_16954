# Anti-cheat audit

Scope: the reference solution must repair mechanisms in
`environment/app/`, and the verifier must reject named shortcuts.

Checks executed by `tests/test_anti_cheat.py` as part of the suite:

1. Application code contains no socket, urllib, requests, subprocess or
   shell invocation, and never references the verifier files.
2. Neither solution implementation contains any verifier fixture
   identifier, so neither can special-case the graded scenarios.
3. `solution/solve.sh` applies one of the two solution patches to the
   target tree; it does not read the verifier and does not fetch
   anything from the network.
4. Every third-party module imported by application code is pinned in the
   Dockerfile, and no banned dependency name appears there.

Shortcut rejection is executed, not asserted: `audit/verify_all.sh` builds
four shortcut variants on top of the reference (drop stuck sagas, skip
webhook dedup, skip stalled outbox events, sleep instead of locks) and
records each verifier exit code in `audit/negative_controls.txt`. All four
must be rejected. The isolated model trial record is in
`audit/model_trial_log.jsonl` and `audit/model_trial_report.md`; the trial
saw only `environment/`, `instruction.md` and `task.yaml`.
