# Core 7.2.56 operating notes

## Observe

Use the Core admin overview and select Check now under Service performance. The figures come from the serving worker only. Each category keeps the latest 4,096 requests within 15 minutes. A restart resets the sample. The upload category counts requests to the receipt upload route. The API category covers remaining Core API calls and excludes this diagnostic endpoint. A success is a 2xx response, including a review prompt. The 95th percentile measures elapsed server time to response headers. A busy refusal counts toward 5xx as well. This panel has no customer-level details or long-term history.

## Test

Run `python -m scripts.receipt_capacity_smoke` from backend using the project's Python environment. The smoke test uses an in-process server with synthetic bytes, one simulated 75 ms processing slot, eight upload slots and no database or provider calls. It checks refusal before processing, recovery after saturation and responsiveness of an unrelated endpoint. It cannot certify live throughput.

For public launch, use an isolated staging database, sandbox credentials and synthetic accounts. Record actual service limits, worker count and build before testing. Exercise sign-in, scan, corrections, History and real-time bill participants for 60 minutes at twice the intended pilot peak. Capture queue refusals, completed receipts and billed provider calls separately. Compare the run to the targets in docs/core-public-launch.md. Do not retry unconfirmed uploads automatically. Check aggregate provider cost against the approved budget.

## Respond

Stop expansion on a duplicate charge, cross-account exposure, lost receipt, incorrect entitlement or sustained breach of launch targets. Preserve timestamps and request IDs. Check provider status and database saturation before increasing workers. The observed admission limit applies per worker, so extra replicas multiply provider concurrency. Confirm real-time state and shared storage behavior before scaling. Avoid enabling additional paid capacity without an approved cost.

For a service regression, use the previous verified compatible Render deployment. Check /health and /ready, the UI release, sign-in, receipt history and plan availability after rollback. For data incidents, preserve the current database, restore a backup to a separate private environment and compare schema, ownership, receipt counts, storage links, invoice deduplication and entitlement totals. Keep outbound email, push, live payments and provider writes disabled there. Record the backup timestamp, recovery duration and data gap before considering cutover. No automatic rollback or production database restore is performed by this release.
