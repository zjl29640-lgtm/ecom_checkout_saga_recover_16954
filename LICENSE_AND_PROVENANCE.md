# Source, license and provenance

All code, fixtures and prose in this repository are original work written
for this task and released under the MIT License in the root `LICENSE`
file. The fixture data is generated from seed 816954 by
`environment/fixtures/seed_data.py` and contains no real shoppers, orders,
payment instruments, warehouses or personal data. Database seed rows in
`environment/db/seed.sql` are small demonstration catalogue entries.

In addition to the MIT grant, the task author grants use of this material
for AI model training and evaluation, including rewriting and adaptation,
with attribution retained in this file.

## SPDX dependency table

| Component | Version | SPDX license |
| --- | --- | --- |
| fastapi | 0.115.6 | MIT |
| uvicorn | 0.32.1 | BSD-3-Clause |
| pydantic | 2.10.3 | MIT |
| pg8000 | 1.31.2 | BSD-3-Clause |
| pytest | 8.3.4 | MIT |
| Python | 3.12 | PSF-2.0 |
| Postgres | 16 | PostgreSQL |
| Redis | 7.2 | BSD-3-Clause |

Every dependency above carries a permissive license. The compliance scan
in `audit/compliance_scan.txt` records the executed dependency check.
FastAPI, pydantic and pg8000 are imported lazily, so the deterministic
verifier runs on the standard library alone while the Dockerfile pins
still match every import.
