# Release plan — reliability and onboarding
Base: Core 7.2.8 / Business 0.6.47 staging. Production remains 7.2.5 / 0.6.43.
## Critical — checkout recovery and source distinction (7.2.9 / 0.6.48)
- Store only merchant/staff-scoped opaque reward ID before submission. Read-only recovery from immutable ledger on network failure/reload/reconnect. No auto-resubmit or second discount. Explicitly block further checkout on this tab until outcome checked; unknown and inconsistent outcomes require review. Browser storage clearing or other devices can lose the pointer; merchant reconciliation remains authoritative. No new schema.
- Explicit fiscal reference vs verified Pruvs purchase code. Verify merchant/program, expiry, linked customer when present, sale amount, prior voucher use, and row lock on server. Store internal reference in reserved namespace, not raw purchase code. Older ledger references are not retroactively certified. Both are merchant-attested, not independent POS confirmation. Validate live migration compatibility and old clients.
- Automated regression: loss after commit, cross-merchant scope, duplicate use, wrong amount, unavailable storage, reload. Run backend tests plus Business node and Core frontend suites. Manually simulate network cut before/after response and confirm a single ledger entry and correct Wallet savings.
## Critical — registration/recovery/subscriptions release gate
- Merchant signup, duplicate email, pending approval, approved login, reset delivery (controlled staging inbox), expired/used token, existing sessions revoked, login and password changes. Check both roles; no account or credential changes in production.
- Stripe test mode: Core + Business checkout recovery, duplicate taps, upgrade proration, downgrade at period end, webhook replay, cancel, failed payment, invoice/email and entitlement consistency. No live charges. Collect test reports and screenshots before promotion.
## High — visibility, searchable history and onboarding
- Single published/approved, time-bounded, location/merchant-active campaign predicate. Test Home/Discover/Map/Business preview with paused/expired/deleted/unapproved cases.
- Cursor pagination and search with stable ordering for receipts and complete merchant queues; scoped by authenticated user/merchant; filter by status, location, dates, merchant/reference. Verify >100 records and account isolation.
- Guided Location → Loyalty → Campaign → Publish with existing records reused, actionable checklist, draft persistence, plan limits and permission enforcement. No implicit publish.
## Medium — expenses, exchange rates, projects, notifications
- Multi-select expenses and explicit selection totals. Currency source and effective rate date preview, no silent rate changes. Project changes synchronized with version/ownership checks. Notifications deep-link to correct destination with safe fallback.
## Rollout
Staging only for this batch. Critical release gates before production. Existing production data, billing terms, credentials and plans unchanged. Infrastructure draft PR #87 separate. 
