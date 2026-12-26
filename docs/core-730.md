# Core 7.3.0 controlled beta candidate

Keep this candidate on staging during validation. Hosted deployments default to paused new account registration. Current users continue to sign in, reset passwords and link existing accounts. This control covers new self-service Core registration only. It does not cap existing users, device count, admin provisioning or merchant registrations.

## Enrollment

1. Set PRUVS_BETA_MODE to paused to stop new registrations, including unfinished OTP and passkey registration. Apply settings to every instance. Verify the registration screen, the public config field registration and Admin → Overview → Service performance → Check now.
2. After pilot approval, set PRUVS_BETA_EMAILS privately to a comma-separated cumulative list of verified invitation addresses, PRUVS_BETA_LIMIT to 25, and PRUVS_BETA_MODE to invite. Never commit addresses or put them in logs. Changing the list does not revoke existing sessions. Keep previous invitees in the list to count them against the cohort ceiling.
3. Invalid settings, empty lists and over-limit lists close enrollment. Test an uninvited address, an invited address and an existing account. Verify a paused registration cannot finish using a previously issued code. No invitation messages are sent automatically.
4. Only increase to 100 and then 500 after separate cohort review. Observe at least 48 hours per step with a meal-time peak. Stop for duplicate charges, incorrect entitlements, lost data, cross-account exposure or material service degradation. Keep the prior compatible build available. Reverting to pre-beta code removes registration controls.

## Evidence still required

- Label 100 real receipts independently. See backend/RECEIPT-BENCHMARK.md. The optional local command python -m scripts.till_smoke uses ImageMagick, DejaVu Sans Mono and Tesseract for synthetic geometry only.
- On actual Android devices check camera permissions and manual shutter, enrollment, recovery, biometric re-entry, notification destinations, offline reconnect, invite and shared totals. Check GPS distance and merchant approval through redemption and a duplicate attempt.
- Use only sandbox credentials for hosted 3DS completion and abandonment, payment return after connectivity loss, upgrade and deferred downgrade, and email delivery. Verify exactly one intended payment and entitlement. No paid production test.
- Compare the isolated load rehearsal with real staging HTTP, provider latency, credit deltas, connection pool and memory measurements. Restore a real encrypted backup to an isolated environment with outgoing tasks disabled and rehearse rollback.
- Review distribution eligibility, privacy, quotas, paid access exceptions and support coverage before any wider rollout.
