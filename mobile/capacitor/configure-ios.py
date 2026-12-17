from pathlib import Path
import json, plistlib, os
from PIL import Image
root=Path(__file__).resolve().parent
app=root/'ios/App/App'
p=app/'Info.plist'
with p.open('rb') as f: info=plistlib.load(f)
info['NSFaceIDUsageDescription']='Unlock your active Pruvs session using Face ID.'
info['NSCameraUsageDescription']='Pruvs uses the camera to scan receipts and QR codes.'
info['NSPhotoLibraryUsageDescription']='Select receipt images to upload and organize your expenses.'
info['NSLocationWhenInUseUsageDescription']='Find loyalty offers near you when you choose to share your location.'
info['NSLocationAlwaysAndWhenInUseUsageDescription']=info['NSLocationWhenInUseUsageDescription']
info['CFBundleDisplayName']='Pruvs Stage' if os.environ.get('PRUVS_MOBILE_ENV','staging')=='staging' else 'Pruvs'
info['CFBundleURLTypes']=[*info.get('CFBundleURLTypes',[]),{
    'CFBundleURLName':'Pruvs Sign In','CFBundleURLSchemes':['$(PRODUCT_BUNDLE_IDENTIFIER)']
}]
# Keep Apple's default App Transport Security; no arbitrary-load exceptions.
with p.open('wb') as f: plistlib.dump(info,f)
asset=app/'Assets.xcassets/AppIcon.appiconset'
asset.mkdir(parents=True,exist_ok=True)
icon=Image.open(root.parent/'google-play/icon.png').convert('RGBA')
bg=Image.new('RGBA',icon.size,'white')
bg.alpha_composite(icon)
bg.convert('RGB').resize((1024,1024),Image.Resampling.LANCZOS).save(asset/'AppIcon-1024.png')
(asset/'Contents.json').write_text(json.dumps({'images':[{'filename':'AppIcon-1024.png','idiom':'universal','platform':'ios','size':'1024x1024'}],'info':{'author':'xcode','version':1}},indent=2)+'\n')

# Forward native APNs callbacks to the Capacitor plugin.
delegate=app/'AppDelegate.swift'
swift=delegate.read_text()
anchor='class AppDelegate: UIResponder, UIApplicationDelegate {'
assert swift.count(anchor)==1
swift=swift.replace(anchor,anchor+'''
    func application(_ application: UIApplication, didRegisterForRemoteNotificationsWithDeviceToken deviceToken: Data) {
        NotificationCenter.default.post(name: .capacitorDidRegisterForRemoteNotifications, object: deviceToken)
    }

    func application(_ application: UIApplication, didFailToRegisterForRemoteNotificationsWithError error: Error) {
        NotificationCenter.default.post(name: .capacitorDidFailToRegisterForRemoteNotifications, object: error)
    }
''')
delegate.write_text(swift)
# Only attach APNs capability for builds explicitly configured by the signing owner.
if os.environ.get('PRUVS_IOS_PUSH_CONFIGURED')=='true':
    entitlements=app/'App.entitlements'
    with entitlements.open('wb') as f: plistlib.dump({'aps-environment':os.environ.get('PRUVS_APNS_ENTITLEMENT','development')},f)
    project=root/'ios/App/App.xcodeproj/project.pbxproj'
    text=project.read_text()
    import re
    text,count=re.subn(r'(INFOPLIST_FILE = App/Info.plist;)',r'CODE_SIGN_ENTITLEMENTS = App/App.entitlements;\n\t\t\t\t\1',text)
    assert count>=2
    project.write_text(text)
