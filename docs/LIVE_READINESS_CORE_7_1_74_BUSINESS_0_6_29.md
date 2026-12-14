# Live readiness — Core 7.1.74 / Business 0.6.29

**Status: NOT READY FOR PRODUCTION.** This is the current release candidate in
the staging branch, not an approved live release. Keep production on its current
deployment until the gates below are recorded as passed.

## Verified release state (2026-12-02)

| Environment | Render service | Observed state |
|---|---|---|
| Staging | `Pruvs-staging`, branch `staging/core-7.1.74-business-0.6.27-loyalty-management` | Commit `75f0078` is live. Deploy of candidate `1135b3e` failed during build. |
| Production | `Pruvs`, branch `main`, combined Core + Business | Commit `d9e250c` is live; its source reports Core `7.1.66` and Business `0.6.22`. |

The candidate source reports Core `7.1.74` and Business `0.6.29`. Render's
latest staging build failed in `tests/test_stage_schema_v066.py`: its expected
schema map did not include `campaign_ai_widgets`, which the new readiness code
now reports. The test expectations were updated and the exact Render build
test set plus the campaign widget tests pass locally (24 passed).

The Render staging branch name still ends in Business `0.6.27`, while the
candidate source reports `0.6.29`. Align the release branch/service label
before recording final artifact identity.

The failed build never reached the staging start command. The new additive
Business migration `b18_0727_campaign_widgets_ai_profiles.sql` has therefore
not been applied by that deployment. The prior live startup logs verify only
the earlier migrations through b17. Do not treat the candidate as deployed or
the new AI profile/widget tables as ready.

## Staging gates

1. The schema-test correction is pushed to the staging branch at `6528cf0`,
   followed by this readiness document. Render auto-deploy is disabled for
   this service. The next step is a manual staging deploy after reviewing the
   commit and confirming the staging-only migration credential is available
   if the Business app role lacks DDL permission.
2. Confirm the deploy becomes `live` on the expected commit. Check `/health`,
   `/api/v1/release`, `/business/health`, and `/business/ready`; require the
   expected versions and `ready` status.
3. Confirm b18 applied and all three tables are present:
   `merchant_campaign_ai_profiles_v0727`,
   `merchant_campaign_ai_edits_v0727`, and
   `merchant_campaign_widget_usage_v0727`. If the application role cannot
   create tables, use the temporary staging-only migration credential through
   the guarded runner, verify the migration, then remove that credential.
4. Perform authenticated Business acceptance with owner, manager and
   platform-admin roles:
   - Create, edit and publish a campaign; editing must update the same record,
     not create a duplicate.
   - Confirm no more than three campaign widgets can be created per merchant
     per month and only one can be live; check clear quota messaging.
   - Save an individual AI script, generate copy/story media, edit the copy,
     and confirm another staff account cannot see that private script/history.
   - Select up to five gallery images in one import action; verify ordering,
     cover image, automatic carousel, generated short-story playback, and
     retry/delete behavior for failed media.
   - Verify image rights/consent, file size/type validation, upload limits,
     and no public display of drafts.
5. Complete the cross-app loyalty acceptance below with real staging accounts
   and retain screenshots or a test record for each state transition.

## Cross-app loyalty acceptance still required

- Location inactive: programs and campaigns cannot be published or discovered.
- Program draft/paused/archived: only valid programs expose publish actions;
  paused campaigns cannot be republished until the blocking condition is fixed.
- One active campaign per loyalty program, enforced on the server under
  simultaneous publish attempts.
- Campaign edit preserves identity, media, criteria, history and customer
  progress; it does not silently duplicate the campaign.
- Business publish/unpublish/republish state matches Core Campaign Library,
  Core Home and Wallet & Rewards. Home and Rewards must show the intended
  full image/card, not only a text reward row.
- Receipt consent, eligibility, merchant approval, stamp credit, reward unlock,
  QR verification, completed sale, single-use redemption and rejoin behavior
  all match the same user, location, program and campaign.
- Confirm the receipt-verification eligibility request uses the authenticated
  `/api/v1/loyalty/...` route; a missing `/loyalty` prefix previously returned
  the frontend fallback message instead of eligibility.
- Archive/delete remains blocked while records depend on the item, with a
  direct link to the precise blocking record. Once dependencies are retired,
  deletion completes without removing audit or financial history.
- Confirm the prior `Active reward code not found` issue is resolved using a
  fresh reward from the same staging customer and campaign.
- Test Romanian and English, mobile/PWA and desktop, browser back/refresh,
  login persistence, and user-visible errors.

## Production promotion gates

- Production is a combined Core + Business Render service on the `main` branch
  with auto-deploy enabled. Do not merge this candidate to `main` until staging
  acceptance is signed off; a merge can start a production deploy immediately.
- The production database requires a separate reviewed migration plan for b18.
  The existing migration runner deliberately accepts only
  `pruvs_business_staging`; do not point it at production or weaken that guard.
  Prepare a production-safe, additive migration procedure, verify foreign-key
  prerequisites, take and restore-test a production backup, then verify table
  grants and migration state before app promotion.
- Reconcile production environment variables for AI/media storage without
  revealing secret values. Confirm provider limits, allowed origins, storage
  bucket permissions, billing/quota behavior and alerts.
- Render currently reports the production service on the Free plan with one
  instance. Decide capacity and availability expectations before customer
  launch; recent service metrics returned no HTTP latency/request series, so
  there is no verified production baseline yet.
- Confirm the correct production artifact/build SHA, health endpoint,
  migration ordering, monitoring owner, incident contact and application
  rollback procedure. A code rollback does not roll back a database migration.

## Local verification performed

```text
python -m pytest -q tests/test_combined_platform_routes.py \
  tests/test_stage_schema_v066.py \
  tests/test_campaign_ai_widgets_v0727.py
24 passed
```

```text
npm test -- customer-receipt-reuse-v7159.test.jsx
4 passed
```

No production deployment, production database query, migration, or secret
inspection was performed for this readiness review.
