# Pruvs public launch plan

26 December 2026 · Proposed sequence for Romanian web and Android users. Core is the launch product. Merchant participation is included wherever rewards are offered. iOS native distribution is a separate release decision.

## Starting point

Core 7.2.51 brings a read-only admin discrepancy list. The filter compares saved records. Use the per-account Stripe check to verify a flagged case. Neither tool repairs entitlements. The latest reviewed production configuration has a single 0.5 CPU, 512 MiB service instance. A recent quiet hour cannot establish peak capacity. The 1.0.53 QA APK points to production and predates recent web changes.

The targets below are proposed go/no-go criteria. Record actual results, commit ID, environment, test window, sample sizes, owner and exceptions in each release review. A passing build alone cannot authorize expansion.

## Proposed releases

| Release | Work and evidence required before advancing |
| --- | --- |
| 7.2.52 | Integrate the receipt queue and account guards from #166 and #168 on top of current billing. Check two tabs, logout during upload and payment recovery, re-login, expired sessions, IndexedDB and pending requests. No account may see another account's data. Rejected uploads must consume zero credits. Retry only once after explicit refusal before processing. |
| 7.2.53 | Exercise the full receipt path on isolated staging with synthetic data. Start with 1, 4, 8 and 16 concurrent scanners. Run slow uploads, disconnects, timeouts and duplicates. Compare at least 100 varied Romanian receipts to manually checked totals, including decimals, discounts, weighted items and tips. Track timing, corrections, provider calls, cost per accepted scan and credit usage. Reconcile the Plus description of 15 scans with the displayed quota of 12 against approved terms before selling widely. |
| 7.2.54 | Test billing end to end using Stripe test mode. Complete and abandon an interactive bank challenge, cancel Pro then open Plus, lose connectivity after confirmation, replay delayed events, pay a failed renewal, upgrade for the difference and downgrade at renewal. Require exactly one intended payment and allowance period, with no paid access from an unverified invoice. Check invoice delivery and resolve unexplained discrepancies with the admin tools. |
| 7.2.55 | Test registration, recovery, supported sign-in providers and account deletion on physical devices. Check scan, split, 0.01 RON rounding, invite and reconnect, expense PDF, merchant approval, GPS distance, voucher redemption and duplicate rejection. Confirm receipt access, admin permissions, location retention, export/deletion and privacy disclosures with the responsible reviewers. |
| 7.2.56 | Run a production-like 60-minute mixed load test at twice the intended pilot peak. Measure p95, queue refusals, provider throttling, DB pool wait, CPU, peak memory, storage, error rate and cost. Verify alerts, restore an isolated backup and rehearse rollback. Size resources from results. Review shared session, job and real-time state before adding replicas. |
| 7.2.57 | Build fresh staging and release Android packages with distinct endpoints, check upgrades from the installed build, signing and return links, push and biometrics. Review store payment eligibility and testing requirements early. Run a closed pilot of 25, then 100, then 500 invited users as capacity allows. |
| 7.3.0 | Increase access in measured cohorts. Start with 5%, then 25%, then 100% of the approved audience. Enforce the tested concurrency ceiling and keep the last known good release available. |

## Launch decision

- Proposed service targets are p95 below 2 seconds for ordinary interactive requests and below 20 seconds for receipt completion. Require under 1% failed eligible scans after retry, under 0.5% HTTP 5xx, at least 99.5% crash-free Android sessions and sustained memory below 80% of the limit. Report explicit busy responses separately as well. Insufficient samples mean more testing.
- At each pilot expansion, review at least 48 hours including a meal-time peak. Use a seven-day stable pilot before public expansion. Monitor support volume and OCR spend against an agreed budget. Do not equate registrations with simultaneous users.
- Stop expansion immediately for cross-account exposure, duplicate charges, incorrect entitlements, lost receipts or unreconciled totals. Pause the affected flow, preserve redacted request IDs, roll back to the last compatible release and reconcile affected records before resuming. Never replay a payment blindly.
- Start Android compliance work alongside 7.2.52. Check the actual Play account type and production access. Confirm the permitted subscription purchase path for each market and distribution channel before enabling paid checkout. See [Google Play payments](https://support.google.com/googleplay/android-developer/answer/9858738?hl=en) and [closed testing](https://support.google.com/googleplay/android-developer/answer/14151465?hl=en).

## Timing

Allow roughly 2–3 weeks for an invite-only web pilot if the early checks pass, and 5–8 weeks for a phased public launch if issues are resolved promptly. Store approval, actual infrastructure capacity and unresolved safety or payment defects can extend that window. These are engineering estimates, not release commitments.
