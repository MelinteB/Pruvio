from pathlib import Path
import re, shutil
import xml.etree.ElementTree as ET
root=Path(__file__).resolve().parent
android=root/'android'
app=android/'app'
java=app/'src/main/java/io/pruvs/core/MainActivity.java'
assert java.is_file(), java
shutil.copyfile(root/'native/MainActivity.java',java)
gradle=app/'build.gradle'
s=gradle.read_text()
s,n=re.subn(r'versionCode\s+\d+', 'versionCode 9',s); assert n==1
s,n=re.subn(r'versionName\s+"[^"]+"', 'versionName "1.0.8"',s); assert n==1
# Give debug installs a separate identity; never overwrite the existing store app.
s,n=re.subn(r'buildTypes\s*\{', 'buildTypes {\\n        debug { applicationIdSuffix ".qa" }',s); assert n==1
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
a.set('{'+ns+'}usesCleartextTraffic','false')
a.set('{'+ns+'}allowBackup','false')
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
