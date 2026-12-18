# Pruvs Core 7.2.16 release candidate

This release changes paid plan management in Core web and mobile OAuth returns. The Android 1.0.23 build contains the sign-in layout and browser selection changes. Paid changes remain disabled in the standalone Android preview. Business live billing remains disabled.

## Release checks

1. Deploy the staging candidate first. Verify Core and Business health, release metadata and the Core billing readiness screen. Confirm that staging uses Stripe test credentials, the test webhook and its own RON catalog. No database migration or price change is required.
2. With a sandbox customer on Plus, compare the displayed unused credit, new plan charge, total due and renewal date against Stripe. Refresh a quote after five minutes. Confirm that a changed price or replaced quote prevents checkout. Submit twice and simulate a lost response. Verify only one subscription update and invoice.
3. Exercise successful payment, 3-D Secure, failure and retry. Verify that only a matched paid invoice activates Pro. Test duplicate and reordered webhook deliveries. Confirm that the prior paid plan stays available through its paid period after a failed payment. Review recovery from an unpaid invoice in Billing.
4. Schedule Pro to Plus, cancel the schedule and reschedule it. Advance a Stripe test clock to renewal. The old tier must remain available until renewal. Check both the new grant and the usage window after the lower invoice is paid. Exercise a scheduled cancellation and explicitly resume it before attempting an upgrade.
5. Check receipt and report limits across calendar month rollover. Existing grants without an exact recorded start use a monthly boundary derived from the paid-through date. Check short months for customers billed on days 29–31. Subsequent verified periods store the Stripe start and end.
6. On Android verify biometric sign-in directly under the password form. Test LinkedIn authorization, cancellation, delayed duplicate return, email ownership confirmation, and a pending invitation. Test Chrome Auth Tab and the default browser fallback. Check TikTok Login Kit approval, registered web callback, app credentials, and sandbox target users separately.
7. For production verify the Core RON payment portal prevents price changes. Confirm access to subscription updates, invoice previews, price lookup and schedule management. Check the webhook endpoint and notification capabilities. Keep existing prices unchanged.

## Recovery

Revert the candidate if validation fails. Inspect Stripe invoices and schedules before retrying uncertain changes. A code rollback cannot reverse a payment or schedule. Reconcile already-paid invoices with Core before reopening changes.
