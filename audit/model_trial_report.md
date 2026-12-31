# Isolated Blind Model Trial Report

## Protocol

This trial ran an independent external AI model (`gpt-6.3-astra` via OpenAI Codex CLI `--json`) inside a physically isolated clean-room workspace containing only the starter source tree and task environment. Hidden tests, solutions, checkpoints, and audit files were absent during every model turn and were never shown or applied to the trial workspace.

## Measured Results

| Step | Stage | Model | Input / Output Tokens (API Metered) | Wall Time | Outcome |
| ---: | :--- | :--- | :--- | ---: | :--- |
| 1 | blind_model_attempt_M1 | gpt-6.3-astra | 20579 / 1218 | 28.785 s | edited 2 file(s) |
| 2 | blind_model_attempt_M2 | gpt-6.3-astra | 18233 / 53 | 5.179 s | edited 0 file(s) |
| 3 | blind_model_attempt_M3 | gpt-6.3-astra | 18945 / 423 | 12.602 s | edited 1 file(s) |
| 4 | blind_model_attempt_M4 | gpt-6.3-astra | 18613 / 424 | 12.914 s | edited 1 file(s) |
| 5 | blind_model_live_grading | gpt-6.3-astra (cumulative clean-room diff) | 0 / 0 | 44.386 s | exit 1; Ran 70 tests in 12.599s / FAILED (failures=6, skipped=2) |

## Calibration Summary

- Total API-metered tokens consumed: `76370` input tokens, `2118` output tokens.
- Distinct files modified autonomously by the blind model: `4` (`environment/app/checkout_api.py, environment/app/inventory_lock.py, environment/app/outbox_relay.py, environment/app/payment_webhook.py`).
- Complete unified diff preserved in `audit/model_trial_diff.patch` (`4750` bytes), verified clean with `git apply --check`.
- Final blind model live grading outcome: `exit 1` (`exit 1; Ran 70 tests in 12.599s | FAILED (failures=6, skipped=2)`).
