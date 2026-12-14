# Core 7.1.87 + Business production integration

**Not deployable yet.** This branch preserves main and imports non-overlapping staging source changes. The remaining overlapping paths need three-way reconciliation and integrated tests. Never deploy this incomplete branch or run it against production data.

Pinned production: `830dc9fa08684bc2efe16412556a8dc3cffb3e00`

Pinned staging: `822d2cd1fa429c633103c92c16e28d29bbbfe8c0`

Merge base: `fdca2c04834f8371f136bb0b0e697f58b412681b`

## Overlapping files awaiting reconciliation

- [x] `backend/app/models/social_identity.py`
- [x] `backend/app/react_app/admin_reporting.py`
- [x] `backend/app/react_app/api.py`
- [x] `backend/app/react_app/bill_projects_v7141.py`
- [x] `backend/app/react_app/billing.py`
- [x] `backend/app/react_app/loyalty_v06.py`
- [x] `backend/app/react_app/social_auth.py`
- [x] `backend/app/react_app/staging_stripe_catalog.py`
- [x] `backend/app/react_app/subscription_schedule.py`
- [x] `backend/app/react_main.py`
- [x] `backend/app/reliability.py`
- [x] `backend/app/services/admin_dashboard_service.py`
- [x] `backend/app/services/onboarding_otp_service.py`
- [x] `backend/business/billing.py`
- [x] `backend/business/customer_pilot_eligibility_v0614.py`
- [x] `backend/business/login_security.py`
- [x] `backend/business/main.py`
- [x] `backend/business/password_recovery.py`
- [x] `backend/business/pilot_v05.py`
- [x] `backend/business/pilot_v06.py`
- [x] `backend/business/pilot_v12.py`
- [x] `backend/business_frontend/public/merchant-enroll.html`
- [x] `backend/business_frontend/public/merchant-enroll.js`
- [x] `backend/business_frontend/public/merchant-reset.js`
- [x] `backend/business_frontend/src/AdminWorkspace.jsx`
- [x] `backend/business_frontend/src/BusinessBilling.jsx`
- [x] `backend/business_frontend/src/i18n.jsx`
- [x] `backend/business_frontend/src/main.jsx`
- [x] `backend/frontend/src/Account.jsx`
- [x] `backend/frontend/src/Admin.jsx`
- [x] `backend/frontend/src/AdminDashboard.jsx`
- [x] `backend/frontend/src/Auth.jsx`
- [x] `backend/frontend/src/Bill.jsx`
- [x] `backend/frontend/src/BillProjects.jsx`
- [x] `backend/frontend/src/CampaignCarousel.jsx`
- [x] `backend/frontend/src/CampaignCreative.jsx`
- [x] `backend/frontend/src/CustomerReceiptCode.jsx`
- [x] `backend/frontend/src/Expenses.jsx`
- [x] `backend/frontend/src/LoginMethodGrid.jsx`
- [x] `backend/frontend/src/Membership.jsx`
- [x] `backend/frontend/src/OfferLocation.jsx`
- [x] `backend/frontend/src/PhoneNumberField.jsx`
- [x] `backend/frontend/src/PromotionsPreview.jsx`
- [x] `backend/frontend/src/Receipts.jsx`
- [x] `backend/frontend/src/Rewards.jsx`
- [x] `backend/frontend/src/floating_bill_workspace.test.jsx`
- [x] `backend/frontend/src/i18n.js`
- [x] `backend/frontend/src/join_registration_redirect.test.jsx`
- [x] `backend/frontend/src/login_method_grid.test.jsx`
- [x] `backend/frontend/src/main.jsx`
- [x] `backend/frontend/src/organized_workspace.test.jsx`
- [x] `backend/frontend/src/professional/BrandExperience.jsx`
- [x] `backend/frontend/src/professional/CorePages.jsx`
- [x] `backend/frontend/src/professional/InviteDialog.jsx`
- [x] `backend/frontend/src/workflows.test.jsx`
- [x] `backend/requirements.txt`
- [x] `backend/tests/test_admin_reporting.py`
- [x] `backend/tests/test_bill_projects_v7141.py`
- [x] `backend/tests/test_business_studio_mobile_layout_v0617.py`
- [x] `backend/tests/test_campaign_editable_brief_v0617.py`
- [x] `backend/tests/test_campaign_library_v0615.py`
- [x] `backend/tests/test_identity_provider_contract_v7167.py`
- [x] `backend/tests/test_participant_i18n_notifications_v7_1_27.py`
- [x] `backend/tests/test_projects_v7143.py`
- [x] `backend/tests/test_pruvs_design_2027_foundation.py`
- [x] `backend/tests/test_responsive_clean_ui_v7161.py`
- [x] `backend/tests/test_stripe_configuration.py`

## Production-only files preserved

- `.github/workflows/core-android-package.yml`
- `.github/workflows/core-mobile.yml`
- `.github/workflows/verify-core-google-oauth.yml`
- `.github/workflows/verify-core-login-method-picker.yml`
- `backend/app/models/pruvs_billing.py`
- `backend/app/platform_production.py`
- `backend/app/react_app/checkout_attempt.py`
- `backend/app/react_app/google_auth.py`
- `backend/app/react_app/loyalty_gateway.py`
- `backend/app/services/account_deletion.py`
- `backend/business/config.py`
- `backend/business/login_options.py`
- `backend/business/merchant_reviews.py`
- `backend/business_frontend/index.html`
- `backend/business_frontend/public/merchant-login-entry.js`
- `backend/business_frontend/src/MerchantReviews.jsx`
- `backend/business_frontend/src/login-actions.css`
- `backend/docs/core-social-login-setup.md`
- `backend/docs/google-oauth-core-setup-20261124.md`
- `backend/frontend/src/ItemSwipeGesture.jsx`
- `backend/frontend/src/ReceiptLoyaltyOpportunity.jsx`
- `backend/frontend/src/ReceiptSubmission.jsx`
- `backend/migrations/c1_checkout_attempts_20261210.sql`
- `backend/migrations/c1_social_accounts_20261124.sql`
- `backend/scripts/apply_business_0643_production.py`
- `backend/scripts/apply_core_7183.py`
- `backend/scripts/provision_production_business_admin.py`
- `backend/scripts/sync_core_ron_catalog.py`
- `backend/tests/test_business_login_options.py`
- `backend/tests/test_business_pending_password_recovery.py`
- `backend/tests/test_checkout_attempt_recovery.py`
- `backend/tests/test_core_live_billing_readiness.py`
- `backend/tests/test_google_social_auth_20261124.py`
- `backend/tests/test_merchant_review_approval.py`
- `backend/tests/test_platform_production_v7166.py`
- `backend/tests/test_production_business_admin_bootstrap.py`
- `backend/tests/test_production_loyalty_bridge.py`
- `docs/BUSINESS_0643_PRODUCTION_PROMOTION.md`
- `mobile/core/.gitignore`
- `mobile/core/App.js`
- `mobile/core/README.md`
- `mobile/core/app.json`
- `mobile/core/assets/icon.png`
- `mobile/core/eas.json`
- `mobile/core/index.js`
- `mobile/core/package-lock.json`
- `mobile/core/package.json`
- `mobile/core/split.mjs`
- `mobile/core/split.test.mjs`
- `mobile/google-play/README.md`
- `mobile/google-play/Sign-PruvsCore.ps1`
- `mobile/google-play/en-GB/feature.png`
- `mobile/google-play/en-GB/listing.txt`
- `mobile/google-play/icon.png`
- `mobile/google-play/ro-RO/feature.png`
- `mobile/google-play/ro-RO/listing.txt`
- `mobile/qa/android_smoke.py`

## Validation gates

- Preserve production checkout attempts/idempotency, live Stripe guards and catalog, OAuth/auth, merchant review/admin, production database checks and mobile packaging.
- Build both frontends and run full relevant regression suites on isolated test data.
- Test combined release on staging before production. No live Stripe configuration or production records changed by this branch.

## UI conflict decisions

Preserve the accepted staging split-bill, receipt capture, Project and QR-first join experiences rather than restoring superseded production layout. Preserve the existing Project invite revocation action and campaign label localization. These choices still require integration regression tests.

Retain production PyJWT minimum version 2.10 and merchant review/registration translations, alongside staging campaign discovery and Core localization.

## Production protection decisions

Retain live/test Stripe mode verification, persistent checkout idempotency, exact price verification, invoice reporting mode, Business production payment availability guards, pending merchant approval/recovery rules, merchant review administration, verified external identity handling and persisted registration language. The native three-way resolver retains nonconflicting staging additions around the selected hunks. No live payment settings changed.

## Final UI decisions

Preserve production registration language persistence, social identity verification and payment/admin translations. Keep staging mobile layout, QR-first join, campaign expiry, wallet voucher handling, phone localization and enabled-provider-only login presentation. Language changes update only language, without overwriting notification preferences. Tests reflect the actual animated Home composition and merged People & Payment navigation. All choices remain subject to integration validation.

## Integrated candidate

All overlapping paths have been reconciled. Core candidate 7.1.88 distinguishes the combined build from staging 7.1.87. The release is **not approved for production** until the combined CI and staging verification gates pass.
