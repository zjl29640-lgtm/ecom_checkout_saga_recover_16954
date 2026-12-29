# Isolated model trial report

Setup: a strong model worked in `/tmp/isolated_trial_16954` seeing only
`environment/`, `instruction.md` and `task.yaml`. It had no access to the
reference solution or the verifier tests, and wrote its own 19 clause
checks from the instruction before fixing anything.

Pre-fix run, exit 1, nine failures. Verbatim highlights:

    FAIL C1 exactly10 ok=22 oos=10 avail=-12
    FAIL C3 insufficient_funds+coupon code=insufficient_funds unchanged=False
    FAIL C5 duplicate paid=1000
    FAIL C6 relay stalled once d=[2] sink=[2]
    FAIL C8 ledger debits=2300 noncomp=800 stock=15

Post-fix run, exit 0, all 19 checks pass, including:

    PASS C1 exactly10 ok=10 oos=22 avail=0
    PASS C4 recover n=1 sku restored, wallet refunded, coupon released
    PASS C6 relay stalled once d=[1, 2] sink=[1, 2]
    PASS C8 ledger debits=800 noncomp=800 stock=18 sink=[1, 2, 3, 4] chain=True

Edge probes also passed: the 32-way race repeated 20 times stayed at
exactly 10 successes, and 8 concurrent `recover_stuck` calls restored
balances exactly once. The documented unittest command could not run in
the isolated copy because `tests/` was deliberately withheld; that is a
property of the trial setup, not of the task.

Ambiguities the trial surfaced, and the calibration written back into
`instruction.md`: whether `race_hook` must still fire (removal is now
explicitly acceptable), error precedence when several failures apply,
`lock_trace` being exempt from atomicity and recording failed checkouts,
string ordering for lock tie-breaks, duplicate replay winning over amount
checks, the exact `sink` and return contract of `relay`, ghost-saga
handling, and `db_adapter.py` now being named in the file list.
