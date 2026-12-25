from pathlib import Path
import re, shutil
import xml.etree.ElementTree as ET
root=Path(__file__).resolve().parent
android=root/'android'
app=android/'app'
java=app/'src/main/java/io/pruvs/core/MainActivity.java'
assert java.is_file(), java
shutil.copyfile(root/'native/MainActivity.java',java)
shutil.copyfile(root/'native/PruvsAuthTabPlugin.java',java.parent/'PruvsAuthTabPlugin.java')
shutil.copyfile(root/'native/PruvsBiometricPlugin.java',java.parent/'PruvsBiometricPlugin.java')
shutil.copyfile(root/'native/ReceiptSaverPlugin.java',java.parent/'ReceiptSaverPlugin.java')
shutil.copyfile(root/'native/ResumePolicy.java',java.parent/'ResumePolicy.java')
gradle=app/'build.gradle'
s=gradle.read_text()
s,n=re.subn(r'versionCode\s+\d+', 'versionCode 53',s); assert n==1
s,n=re.subn(r'versionName\s+"[^"]+"', 'versionName "1.0.52"',s); assert n==1
# Give debug installs a separate identity; never overwrite the existing store app.
s,n=re.subn(r'buildTypes\s*\{', 'buildTypes {\\n        debug { applicationIdSuffix ".qa" }',s); assert n==1
s,n=re.subn(r'dependencies\s*\{', 'dependencies {\\n    implementation "androidx.browser:browser:1.9.0"\\n    implementation "androidx.biometric:biometric:1.1.0"',s,count=1); assert n==1
gradle.write_text(s)
# Use the existing Pruvs store icon for the generated launcher resources.
from PIL import Image
icon=Image.open(root.parent/'google-play'/'icon.png').convert('RGBA')
res=app/'src/main/res'
for density,size in [('mdpi',48),('hdpi',72),('xhdpi',96),('xxhdpi',144),('xxxhdpi',192)]:
    folder=res/('mipmap-'+density)
    folder.mkdir(exist_ok=True)
    for name in ['ic_launcher','ic_launcher_round']:
        icon.resize((size,size),Image.Resampling.LANCZOS).save(folder/(name+'.png'))
# Remove generated adaptive icon XML pointing at the default Capacitor foreground.
for name in ['ic_launcher.xml','ic_launcher_round.xml']:
    p=res/'mipmap-anydpi-v26'/name
    if p.exists(): p.unlink()
ns='http://schemas.android.com/apk/res/android'
ET.register_namespace('android',ns)
manifest=app/'src/main/AndroidManifest.xml'
tree=ET.parse(manifest); r=tree.getroot(); a=r.find('application')
queries=r.find('queries')
if queries is None: queries=ET.SubElement(r,'queries')
query=ET.SubElement(queries,'intent')
ET.SubElement(query,'action',{'{'+ns+'}name':'android.support.customtabs.action.CustomTabsService'})
ET.SubElement(queries,'package',{'{'+ns+'}name':'com.android.chrome'})
a.set('{'+ns+'}usesCleartextTraffic','false')
a.set('{'+ns+'}allowBackup','false')
a.set('{'+ns+'}icon','@mipmap/ic_launcher')
a.set('{'+ns+'}roundIcon','@mipmap/ic_launcher_round')
if not any(x.get('{'+ns+'}name')=='android.permission.USE_BIOMETRIC' for x in r.findall('uses-permission')):
    ET.SubElement(r,'uses-permission',{'{'+ns+'}name':'android.permission.USE_BIOMETRIC'})
if not any(x.get('{'+ns+'}name')=='android.permission.CAMERA' for x in r.findall('uses-permission')):
    ET.SubElement(r,'uses-permission',{'{'+ns+'}name':'android.permission.CAMERA'})
ET.SubElement(r,'uses-feature',{'{'+ns+'}name':'android.hardware.camera','{'+ns+'}required':'false'})
for permission in ('android.permission.ACCESS_COARSE_LOCATION','android.permission.ACCESS_FINE_LOCATION'):
    if not any(x.get('{'+ns+'}name')==permission for x in r.findall('uses-permission')):
        ET.SubElement(r,'uses-permission',{'{'+ns+'}name':permission})
activity=next(x for x in a.findall('activity') if x.get('{'+ns+'}name','').endswith('MainActivity'))
callback=ET.SubElement(activity,'intent-filter')
for element,value in [('action','android.intent.action.VIEW'),('category','android.intent.category.DEFAULT'),('category','android.intent.category.BROWSABLE')]:
    ET.SubElement(callback,element,{'{'+ns+'}name':value})
ET.SubElement(callback,'data',{'{'+ns+'}scheme':'${applicationId}','{'+ns+'}host':'auth','{'+ns+'}path':'/complete'})
tree.write(manifest,encoding='utf-8',xml_declaration=True)

# Android status-bar icons must be monochrome alpha masks, not the launcher bitmap.
drawable=res/'drawable'
drawable.mkdir(exist_ok=True)
(drawable/'ic_pruvs_notification.xml').write_text('<vector xmlns:android="http://schemas.android.com/apk/res/android" android:width="24dp" android:height="24dp" android:viewportWidth="24" android:viewportHeight="24"><path android:fillColor="#FFFFFFFF" android:pathData="M3,3 L13,3 C22,3 23,15 14,17 L10,17 L10,21 L3,21 L3,14 L13,10 C15,9 14,7 12,7 L3,7 Z"/></vector>')
# Prefer the existing Pruvs notification silhouette if it is a transparent mask.
badge=root.parent.parent/'backend'/'app'/'static'/'pruvs-notification-96.png'
if badge.is_file():
    mask=Image.open(badge).convert('RGBA').getchannel('A')
    if mask.getextrema()==(0,255) and mask.getbbox():
        white=Image.new('RGBA',mask.size,(255,255,255,0))
        white.putalpha(mask)
        (drawable/'ic_pruvs_notification.xml').unlink()
        white.resize((96,96),Image.Resampling.LANCZOS).save(drawable/'ic_pruvs_notification.png')
if not any(x.get('{'+ns+'}name')=='android.permission.POST_NOTIFICATIONS' for x in r.findall('uses-permission')):
    ET.SubElement(r,'uses-permission',{'{'+ns+'}name':'android.permission.POST_NOTIFICATIONS'})
for name,resource in [('com.google.firebase.messaging.default_notification_icon','@drawable/ic_pruvs_notification'),('com.google.firebase.messaging.default_notification_channel_id',None)]:
    if resource: ET.SubElement(a,'meta-data',{'{'+ns+'}name':name,'{'+ns+'}resource':resource})
    else: ET.SubElement(a,'meta-data',{'{'+ns+'}name':name,'{'+ns+'}value':'pruvs_updates'})
tree.write(manifest,encoding='utf-8',xml_declaration=True)
