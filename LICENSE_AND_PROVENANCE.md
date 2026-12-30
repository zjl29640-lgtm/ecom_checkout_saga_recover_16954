# Source, license and provenance

All code, fixtures and prose in this repository are original work written
for this task and released under the MIT License in the root `LICENSE`
file. The fixture data is generated from seed 816954 by
`environment/fixtures/seed_data.py` and contains no real shoppers, orders,
payment instruments, warehouses or personal data. Database seed rows in
`db/init/001_init.sql` are small demonstration catalogue entries.

In addition to the MIT grant, the task author grants use of this material
for AI model training and evaluation, including rewriting and adaptation,
with attribution retained in this file.

## SPDX dependency table

| Component | Version | SPDX license | Kind |
| --- | --- | --- | --- |
| pg8000 | 1.31.2 | BSD-3-Clause | direct |
| redis | 5.2.1 | MIT | direct |
| scramp | 1.4.5 | BSD-3-Clause | transitive via pg8000 |
| asn1crypto | 1.5.1 | MIT | transitive via scramp |
| python-dateutil | 2.9.0.post0 | Apache-2.0 OR BSD-3-Clause | transitive via pg8000 |
| six | 1.16.0 | MIT | transitive via python-dateutil |
| Python | 3.12 | PSF-2.0 | runtime image |
| PostgreSQL | 16.4 | PostgreSQL | runtime image |
| Redis server | 7.2 | BSD-3-Clause | runtime image |

Every dependency above carries a permissive license. The machine readable
inventory is `spdx_inventory.json` and the pinned install set is
`requirements.lock`, which the Dockerfile installs with pip. The database
driver is pg8000 through its DB-API interface and the cache client is
redis-py through `redis.Redis`. No copyleft dependency is present.
