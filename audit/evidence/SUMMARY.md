# Shareable audit evidence summary

The audit used synthetic records, mocked providers, loopback-only browser requests, and disposable test databases. This repository carries the audit reports, test sources, and aggregate benchmark JSON. The original command transcripts remain in the local workspace.

| Verification | Result |
| --- | --- |
| Staging preparation suite | 44 Python tests, desktop and mobile Chromium navigation, dashboard pagination, and static demo flows passed. |
| Staging preparation PostgreSQL | 11 PostgreSQL 16 checks passed. A synthetic dump and restore produced matching data. Live provider verification remains pending. |
| Repository preflight | 44 Python tests, JavaScript syntax checks, and the Chromium flows passed again. The PostgreSQL runner could not start a new disposable container because the host filesystem was full. |
| Dashboard regression | Under the same synthetic 3,600-row workload at eight concurrent requests, the dashboard p95 fell from 2,409.6 ms to 71.7 ms. The median response decreased from 1,005,350 bytes to 941 bytes. |

See the [original benchmark](03-performance.json), [remediation baseline](fixes/04-benchmark-before.json), [remediation result](fixes/04-benchmark-after.json), [full audit](../02-full-audit.md), and [staging runbook](../03-staging-runbook.md).
