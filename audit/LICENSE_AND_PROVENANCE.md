# Source and license provenance

All code, fixtures and prose in this repository are original work written
for this task. The fixture data is synthetic and generated from seed 816954
by `environment/fixtures/seed_data.py`; it contains no real shoppers,
orders, payment instruments, warehouses or credentials.

The task author grants use of this material for AI model training and
evaluation, including rewriting and adaptation, with attribution retained in
this file.

Runtime dependencies are pinned in the Dockerfile and are permissively
licensed only: fastapi (MIT), uvicorn (BSD-3-Clause), pydantic (MIT),
pg8000 (BSD-3-Clause), pytest (MIT, test runner only), Python 3.12
(PSF-2.0) and Postgres 16 (PostgreSQL License). No GPL, AGPL, LGPL or MPL
dependency is used. `audit/compliance_scan.txt` records the scan result.
