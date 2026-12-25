# Core 7.2.43 and Android 1.0.51 rollout

This candidate addresses upload overload. Its synthetic burst test measures gate behavior only. It cannot predict how many simultaneous customers the live OCR provider or database can support.

## Before external access

1. Deploy the candidate to an isolated environment with a test database, sandbox payments, synthetic receipt images and controlled OCR responses. Keep production credentials and user receipts out of the test. The production-targeted QA APK uses the production API. Use a staging-targeted build for combined staging tests.
2. Start with one worker. Run groups of 1, 4, 8 and 16 distinct test accounts. Measure accepted scans, explicit refusals, final failure rate after retry, p95 completion time, database pool wait, scratch storage, memory and provider calls per successful scan. Include slow mobile uploads. Verify that sign-in, bill updates and History stay responsive during the burst.
3. Interrupt a scan after acceptance. Verify History, saved image availability and credit usage before any manual retry. Check free, paid and corrected receipts and both Romanian and English. Each accepted new receipt should consume its intended allowance once. Rejected requests and duplicates should consume none.
4. Verify that public registration, account recovery and deletion, support contact, consent, GPS controls, receipt deletion and subscription recovery work on the final distribution build. Verify the app identifier, signing key, provider redirects, push delivery and store billing configuration separately from the QA package.
5. Start with invited accounts and monitor the results before increasing exposure. Pause expansion for duplicate charges, missing receipts, rising errors, timeouts, storage pressure or degraded non-scan traffic. Establish release thresholds from the staging baseline.

## Operating controls

- PRUVS_UPLOAD_SLOTS defaults to 8 per worker. It covers parsing through response completion. It does not increase OCR concurrency.
- PRUVS_UPLOAD_SECONDS defaults to 120 for receiving the body. The file limit remains 10 MiB. The multipart envelope is capped at 11 MiB.
- PRUVS_SCAN_WAIT_SECONDS defaults to 12. Parsed uploads wait for a worker slot before opening a database session. This short queue is in memory and expires with the worker. Clients need to check History if they lose the response.
- PRUVS_OCR_MAX_INFLIGHT defaults to 1 per worker. Evaluate provider quotas and memory before increasing it. Multiply per-worker limits by worker and replica counts.
- A 503 with X-Pruvs-Scan-State set to not-started and Retry-After of 10 seconds allows one retry with up to 3 seconds of jitter. Preserve both headers through the proxy. Unmarked errors never authorize replay.
- The client stops waiting after 180 seconds per attempt. A timeout does not cancel server work. Check History before trying again.
- Roll back the web service to the previous verified release if needed. No schema migration is required. Older apps show the busy response without auto-retry. New clients skip retries against older servers.
