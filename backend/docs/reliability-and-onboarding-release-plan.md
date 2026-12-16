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

## 7.2.10 / 0.6.49 — staging increment
- Shared published/time eligibility predicate and vertical Discover cards, including city-filtered campaigns. Home still uses the spotlight carousel; existing public feed caps remain. Full cross-surface feed pagination and stale-network policy review are not complete.
- Wallet older receipt search and pagination by merchant label or receipt ID, account-scoped; results join the current receipt selector. Search batches OCR labels across owned receipt IDs; benchmark large accounts before expanding search. No OCR rerun.
- Merchant pending receipt-package queue: five whole packages per page; search by program, location, customer label/identifier or receipt reference, preserve complete packages and approval safeguards. Oversized groups are visible as support-review items, never partially approved. Offset paging refreshes as queue changes; completed claim history and cursor paging remain future work.
- Added tests to the existing staging build; no DDL. Keep the onboarding and medium-priority work separate. Real registration, email and sandbox billing journeys remain mandatory before promotion.

## 7.2.11 / 0.6.50
- Location-scoped onboarding guide from real persisted merchant objects; explicit publication and existing permissions/plan limits. Reuse active location, program and campaign; no automatic create or publish. Refresh overview on return. 
- Expense selection filter, clear selection, rate preview request versioning and converted estimate (not a pinned report quote). 
- Project refresh request sequencing, foreground/reconnect refresh and no editing resets during background polling; notification destination labels and inbox fallback. Remaining multi-user write conflict/version checks require backend work. 
- No new DDL. Keep production unchanged; manual registration, reset and Stripe sandbox journeys remain required before release.

## 7.2.12 / 0.6.51 — release readiness
- Remove duplicate Core subscription change handler, preserving existing explicit production/staging checks and live-mode validation. Do not enable live Business billing: it is deliberately sandbox-only and conflicting environment flags now fail closed.
- Single Business API release constant for health/readiness and API schema; synchronize sidebar version.
- Expand the existing Render test gate: isolated full signup, duplicate address, incorrect OTP, approval, pending-owner recovery, token replay, post-reset session revocation, merchant review permissions, Stripe mode checks, checkout recovery and QR decoding. Test mail transport mocked; no real emails or provider charges. 
- Browser/hosted checkout and email delivery are separate manual staging gates. No production approval until sandbox checkout, upgrade, deferred downgrade, payment failure, webhook replay, invoice and entitlement reconciliation are documented for both apps; no live Business billing activation or fiscal issuance authorized.
- For project concurrency, completed claim history and full campaign feed pagination, retain roadmap items rather than claim completion. Infrastructure PR remains separate.

## 7.2.13 / 0.6.52
- Top-level Rewards navigation: Discover / My wallet / Voucher purchases. Wallet contains joined campaigns and available vouchers only. No deletion of claims, receipts, or redemption data. Legacy saved receipt URL remains accessible. Voucher purchase history reads the existing lifetime savings endpoint independently from wallet and offers.
- Completed Business receipt history: approved/rejected decisions, merchant-scoped read-only metadata, filters and stable offset pagination; pending package approval unchanged. Submitted date is not a decision timestamp. No actual receipt evidence is returned by history. 
- No new migration. Business live billing, real email and hosted Stripe verification, full campaign pagination and concurrent server-side project editing remain separate release gates.

## 7.2.14 / 0.6.53 — campaign pages, settings conflict protection and startup optimization
- Discover uses a single eligible program/creative page (12), stable ordering and server city filtering; Map previews the loaded page and Home periodically refreshes its spotlight. Old API and Wallet membership paths retained. No claim that every Home promotion is shown at once.
- Project settings revision with row lock protects name, cover and smart settlement changes for updated clients; original endpoints retain legacy compatibility. Concurrent allocation and deletion need separate review.
- Batch PostgreSQL schema introspection on both ASGI entrypoints, phase timing logs, per-connection migration lock/statement limits on staging and /platform-health. No Render config change or dependency removal yet; compressed size/boot benchmark pending.
- No new DDL. Keep Business sandbox-only and require real hosted checkout/email/mobile validation before production promotion.
