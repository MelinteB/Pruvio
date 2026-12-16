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
s,n=re.subn(r'versionCode\s+\d+', 'versionCode 1',s); assert n==1
s,n=re.subn(r'versionName\s+"[^"]+"', 'versionName "1.0.0"',s); assert n==1
gradle.write_text(s)
ns='http://schemas.android.com/apk/res/android'
ET.register_namespace('android',ns)
manifest=app/'src/main/AndroidManifest.xml'
tree=ET.parse(manifest); r=tree.getroot(); a=r.find('application')
a.set('{'+ns+'}usesCleartextTraffic','false')
a.set('{'+ns+'}allowBackup','false')
if not any(x.get('{'+ns+'}name')=='android.permission.CAMERA' for x in r.findall('uses-permission')):
    ET.SubElement(r,'uses-permission',{'{'+ns+'}name':'android.permission.CAMERA'})
ET.SubElement(r,'uses-feature',{'{'+ns+'}name':'android.hardware.camera','{'+ns+'}required':'false'})
tree.write(manifest,encoding='utf-8',xml_declaration=True)
