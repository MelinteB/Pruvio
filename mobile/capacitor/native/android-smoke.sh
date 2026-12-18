#!/usr/bin/env bash
set -euo pipefail
# No account credentials or customer information: fresh QA install.
capture(){
  adb exec-out screencap -p > pruvs-android-preview.png || true
  adb shell dumpsys activity activities | grep -E 'mResumedActivity|topResumedActivity' > pruvs-device-diagnostic.txt || true
  adb logcat -d -s AndroidRuntime chromium Capacitor/Console PruvsMobile | tail -n 160 >> pruvs-device-diagnostic.txt || true
}
trap capture EXIT
adb logcat -c
adb install delivery/pruvs-core-qa.apk
adb shell am start -W -n io.pruvs.core.qa/io.pruvs.core.MainActivity
# Poll boundedly for the actual rendered UI, not just a resumed native activity.
ready=0
for attempt in $(seq 1 12); do
  adb shell rm -f /sdcard/pruvs-ui.xml
  if adb shell uiautomator dump /sdcard/pruvs-ui.xml && adb pull /sdcard/pruvs-ui.xml pruvs-ui.xml; then
    if python3 - <<'PY'
import re, subprocess, xml.etree.ElementTree as ET
nodes=list(ET.parse('pruvs-ui.xml').iter('node'))
# Cold API 36 emulators sometimes show a launcher ANR over the resumed app.
# Never dismiss a Pruvs ANR or an unrelated permission / system dialog.
def system_node(resource, text):
    return next((n for n in nodes if n.get('package')=='android'
                 and n.get('resource-id')=='android:id/'+resource
                 and n.get('text')==text),None)
title=system_node('alertTitle',"Quickstep isn't responding")
wait=system_node('aerr_wait','Wait')
if title is not None and wait is not None and wait.get('clickable')=='true' and wait.get('enabled')=='true':
    x1,y1,x2,y2=map(int,re.findall(r'\d+',wait.get('bounds','')))
    print('Quickstep launcher blocked the WebView. Choosing Wait and rechecking the UI.')
    subprocess.run(['adb','shell','input','tap',str((x1+x2)//2),str((y1+y2)//2)],check=True)
    raise SystemExit(2)
# Do not match the application package name or a generic activity title.
texts=[n.get('text','')+' '+n.get('content-desc','') for n in nodes if n.get('package')=='io.pruvs.core.qa']
bounds=[list(map(int,re.findall(r'\d+',n.get('bounds','')))) for n in nodes if n.get('class')=='android.webkit.WebView']
assert any('pruvs' in t.lower() for t in texts), 'Pruvs content not rendered'
assert any(len(b)==4 and b[1]>0 for b in bounds), 'WebView overlaps top system bar'
assert any(re.search(r'sign in|log in|create account|autentific|cont|welcome|bine ai venit|scan',t,re.I) for t in texts), 'No usable Core screen visible'
PY
    then ready=1;break;fi
  fi
  sleep 5
done
adb shell dumpsys activity activities | grep -E 'mResumedActivity|topResumedActivity' | grep -F 'io.pruvs.core.qa'
test "$ready" = 1
