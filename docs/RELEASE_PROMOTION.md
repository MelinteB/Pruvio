# Pruvs release promotion

Production is Render service Pruvs, tracking `main` (auto-deploy). Staging is Pruvs-staging, tracking `staging/core-7.1.74-business-0.6.27-loyalty-management` (manual deploy). Both use separate logical databases and Stripe modes. Never copy environment variables or database credentials between services.

## Repeatable release process
1. Begin new application work from the current production commit; keep application changes in commits separate from staging-only startup/repair commits.
2. Merge or cherry-pick application changes into staging. Run frontend and backend feature tests, then deploy the exact staging commit. Record its SHA and Render deployment ID.
3. Require Render status `live`, successful migrations, HTTP checks for Core and Business, and staging Stripe smoke tests when payment code changes. A successful build alone is insufficient.
4. Create a release branch from current `main`, cherry-pick the validated **application** commits, and open a PR to main. Compare application file contents against the verified staging SHA; review migrations and preserve production-only configuration. Do not copy staging-only startup repair scripts.
5. Merge after checks pass; Render auto-deploys main. Do not trigger another deployment if auto-deploy is already running. Verify production `/health`, Core/Business entry points, release version and deployment logs. Roll back to the last known live commit if necessary; never undo an additive schema change blindly.
6. Merge the new production commit back into staging while retaining staging-only repair scripts. Never force-push either shared branch.

## Database migrations
Every schema change must include an idempotent additive migration and tests. Verify the database name and role before privileged DDL. Keep staging migration credentials temporary and staging-specific. Apply migrations before application startup; verify runtime access with restricted roles. Production migration and startup commands must never point to staging, and vice versa.

## Exception record — Core 7.1.92
The receipt-library and visual release has no new schema changes relative to Core 7.1.91. Core staging checkout migration and Business migration completed, but staging startup exposed a pre-existing missing expense-company logo column from 7.1.90. Production already has that column and checkout table. If promoting independently of staging recovery, record this exception and verify production deployment and receipt smoke tests; do not treat it as a normal release precedent.
