#!/usr/bin/env bash
# Run from backend. Keep the existing dependency set and add frontend test gates.
set -euo pipefail
export PIP_NO_CACHE_DIR=1
python -m pip install -r requirements.txt -r business-requirements.txt
python -m pip check
(cd frontend && npm ci && npm test && npm run build)
python scripts/check_react_build.py
(cd business_frontend && npm ci && npm test && VITE_API_BASE=/business VITE_PRUVS_CUSTOMER_URL= npm run build -- --base=/business/)
python -m pytest -q tests/test_combined_platform_routes.py tests/test_stage_schema_v066.py tests/test_startup_diagnostics.py
# Report only fixed directories, not secrets or user uploads.
du -sh frontend/node_modules business_frontend/node_modules frontend/dist business_frontend/dist
python -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])' | while IFS= read -r site; do du -sh "$site"; du -sh "$site"/* 2>/dev/null | sort -hr | head -n 20 || true; done
# Browser apps are served from dist; JS build/test dependencies are not runtime assets.
rm -rf -- frontend/node_modules business_frontend/node_modules
du -sh frontend/dist business_frontend/dist
