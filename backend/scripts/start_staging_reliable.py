"""Bound staging migration execution before replacing this process with Uvicorn."""
import os
from pathlib import Path
import subprocess
import sys
import time

def main():
    if os.getenv('PRUVS_PLATFORM_COMBINED_STAGING','').strip().lower()!='true' or os.getenv('PRUVS_PLATFORM_COMBINED_PRODUCTION','').strip().lower()=='true':
        raise SystemExit('Refusing staging startup outside staging')
    root=Path(__file__).resolve().parents[1]
    port=int(os.getenv('PORT','10000'))
    if not 1<=port<=65535:
        raise SystemExit('Invalid PORT')
    start=time.monotonic()
    print('startup phase=migrations status=starting',flush=True)
    try:
        subprocess.run([sys.executable,'-u',str(root/'scripts/apply_staging_business_migrations.py')],cwd=root,check=True,timeout=180)
    except subprocess.TimeoutExpired:
        raise SystemExit('startup phase=migrations status=timeout budget_seconds=180') from None
    except subprocess.CalledProcessError:
        raise SystemExit('startup phase=migrations status=failed') from None
    print(f'startup phase=migrations status=ready duration_ms={round((time.monotonic()-start)*1000)}',flush=True)
    os.chdir(root)
    os.execv(sys.executable,[sys.executable,'-u','-m','uvicorn','app.platform_combined:app','--host','0.0.0.0','--port',str(port)])

if __name__=='__main__':
    main()
