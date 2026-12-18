"""Validate public-facing Firebase Android config before Android packaging.

Never print the JSON, API key, or any secret. Manual and first-party builds
must have the correct environment-specific config; fork PRs may build with
native messaging disabled.
"""
import json
import os

environment = os.environ.get("PRUVS_MOBILE_ENV")
projects = {"staging": "pruvs-staging", "production": "pruvs-production"}
if environment not in projects:
    raise SystemExit("Unsupported Android environment.")
raw = os.environ.get("PRUVS_ANDROID_FIREBASE_CONFIG", "")
required = os.environ.get("PRUVS_FIREBASE_REQUIRED", "true").lower() == "true"
if not raw.strip():
    if required:
        raise SystemExit("Missing matching Android Firebase Actions secret.")
    print("No Firebase credentials on external PR; native messaging disabled.")
    raise SystemExit(0)

try:
    config = json.loads(raw)
    if not isinstance(config, dict):
        raise ValueError()
    if "private_key" in config or "client_email" in config:
        raise ValueError()
    if config["project_info"]["project_id"] != projects[environment]:
        raise ValueError()
    if not config["project_info"]["project_number"]:
        raise ValueError()
    package_ids = set()
    for client in config["client"]:
        info = client["client_info"]
        if not info.get("mobilesdk_app_id") or not any(
            key.get("current_key") for key in client.get("api_key", [])
        ):
            raise ValueError()
        package_ids.add(info["android_client_info"]["package_name"])
    expected = {"io.pruvs.core.qa"}
    if environment == "production":
        expected.add("io.pruvs.core")
    if not expected.issubset(package_ids):
        raise ValueError()
except (TypeError, KeyError, ValueError, AttributeError):
    raise SystemExit("Firebase config invalid or does not match the Android environment.") from None
print("Firebase configuration matches the Android environment.")
