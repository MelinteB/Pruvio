# Pruvs deployment reliability — staging trial

Baseline: Core 7.2.4; 50 backend tests passed, 117 warnings; Render uploaded a 3.5 GiB compressed build in 73s; deployment timed out without port binding after about 18 minutes. Later logs show migrations verified and a previous release answering API requests. Cause not proven. Avoid changing the working service while the retry is active.

## Trial configuration (apply only after current retry completes)

Render staging service, backend root:
- Build: `bash scripts/build_staging_reliable.sh`
- Start: `python -u scripts/start_staging_reliable.py`
- Health check: `/platform-health` (configured with the new release, not before).
- Keep current free plan, database URLs, sandbox Stripe, app roles, and storage unchanged.

The build runs Core/Business frontend tests plus existing backend tests and new startup tests, reports dependency sizes, removes frontend node_modules only after builds/tests, retains dist and Python dependencies. The migration launcher exits nonzero after 180s rather than launching a partially migrated service. Database connects 10s; lock wait 5s; statement 30s. Existing DB isolation and migration guards retained. Startup schema column reflection is batched and phases logged. /platform-health verifies startup completion and Business UI availability; /ready remains a Core DB probe. Do not equate health with checkout readiness; verify both apps and billing separately.

## Dependency and startup audit
- Measure actual size contribution of EasyOCR/Torch, CUDA wheels, OpenCV, NiceGUI, ffmpeg and npm modules. OCR code already lazily imports heavy packages. Do not remove OCR fallback or video encoding. Evaluate compatible CPU-only PyTorch wheels in a separate branch, with actual receipt and PDF fallback tests and pinned compatibility. Check production requirement files and pip conflicts independently.
- Measure import time in a staging environment (python -X importtime), record DB schema verification, Stripe sandbox bootstrap, and Core lifespan timings. Stripe startup already has an 8s per-request timeout with no automatic retries. If measured as a bottleneck, move catalog validation to a bounded independent task only after proving checkout remains fail-closed. Do not change Stripe terms or authentication.
- UTC warnings: replace datetime.utcnow() with aware UTC converted to naive UTC only for existing naive database fields; test expiry, payment, notification and serialization compatibility. Do not change DB column timezone types as part of this rollout. Initial small set prepared; remaining warnings inventory and remediation is separate.
- Compare three cold deployments on the same instance plan. Record compressed size, build/upload time, migration duration, import/startup phases and time-to-ready. Goals (not measured): 30% smaller build, startup under 90s after instance starts, no unbounded DDL, no regression to OCR, receipts, chat, campaigns, QR, subscriptions.
- If provisioning delays persist even after size/startup improvements, compare a paid staging plan with current free plan; obtain owner approval before any cost.

## Acceptance and rollout
1. Keep last known good deploy and preserve current commands. Wait for 7.2.4 retry outcome. Review and merge this branch into staging, apply build/start commands, deploy, confirm tests and migration success. Configure health path only after the new endpoint is live; redeploy if needed.
2. Check /platform-health, /health, /ready, /api/v1/release, Business health and both UI routes. Verify authenticated wallet, chat, voucher scan, media story, OCR, Stripe test mode; no customer records altered for testing.
3. Review timings and size; rollback code/config together if regression, never reverse applied additive migrations automatically. Promote only verified common changes to production, using its separate pre-deploy migration process and production credentials. Do not use the staging launcher or staging database role in production.
