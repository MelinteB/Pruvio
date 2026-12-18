"""Native transport for the existing authenticated outbox. No arbitrary endpoints."""
import json, os, re, time
from urllib.parse import urlsplit
import httpx
import jwt

def android_account():
    """Validate the credential envelope without logging credentials."""
    try:
        account=json.loads(os.getenv('PRUVS_FCM_SERVICE_ACCOUNT_JSON',''))
        project=account['project_id']
        if account.get('type')!='service_account' or not re.fullmatch(r'[a-z0-9-]{3,63}',project):
            return None
        email=account['client_email']
        private=account['private_key']
        if not isinstance(email,str) or not email.endswith('.iam.gserviceaccount.com'):
            return None
        if not isinstance(private,str) or not private.startswith('-----BEGIN PRIVATE KEY-----'):
            return None
        host=urlsplit(os.getenv('PUBLIC_BASE_URL','')).hostname
        expected={'pruvs.io':'pruvs-production','pruvs-core-staging.onrender.com':'pruvs-staging'}.get(host)
        if expected and project!=expected:
            return None
        return account
    except (ValueError,TypeError,KeyError,AttributeError):
        return None

def enabled(platform):
    if os.getenv('PRUVS_NATIVE_PUSH_ENABLED','false').lower()!='true':
        return False
    if platform=='android':
        return android_account() is not None
    if platform=='ios':
        return all(os.getenv(k) for k in ('PRUVS_APNS_KEY','PRUVS_APNS_KEY_ID','PRUVS_APNS_TEAM_ID'))
    return False

def clean(platform,token,app_id):
    if app_id not in ('io.pruvs.core','io.pruvs.core.qa'):
        raise ValueError('Unsupported application.')
    if platform=='android' and re.fullmatch(r'[A-Za-z0-9_:\-]{32,4096}',token):
        pass
    elif platform=='ios' and re.fullmatch(r'[0-9a-fA-F]{32,256}',token) and len(token)%2==0:
        token=token.lower()
    else:
        raise ValueError('Invalid native notification token.')
    return {'transport':platform,'token':token,'app_id':app_id}

def send(subscription,payload):
    platform=subscription['transport']
    sub=clean(platform,subscription['token'],subscription['app_id'])
    if not enabled(platform): return 503
    data={'url':payload['url'],'event_id':payload['tag']}
    if platform=='android':
        account=android_account()
        if account is None:return 503
        project=account['project_id']
        if not re.fullmatch(r'[a-z0-9-]{3,63}',project): return 400
        now=int(time.time())
        token=jwt.encode({'iss':account['client_email'],'scope':'https://www.googleapis.com/auth/firebase.messaging','aud':'https://oauth2.googleapis.com/token','iat':now,'exp':now+3600},account['private_key'],algorithm='RS256')
        with httpx.Client(timeout=12,follow_redirects=False) as client:
            auth=client.post('https://oauth2.googleapis.com/token',data={'grant_type':'urn:ietf:params:oauth:grant-type:jwt-bearer','assertion':token})
            if not auth.is_success:return auth.status_code
            result=client.post('https://fcm.googleapis.com/v1/projects/'+project+'/messages:send',headers={'Authorization':'Bearer '+auth.json()['access_token']},json={'message':{'token':sub['token'],'notification':{'title':payload['title'],'body':payload['body']},'data':data,'android':{'priority':'HIGH','ttl':'900s','notification':{'icon':'ic_pruvs_notification','color':'#3979E8','channel_id':'pruvs_updates','tag':payload['tag'],'visibility':'PRIVATE'}}}})
            return result.status_code
    # APNs token environment must match the signed entitlement, not the backend name.
    sandbox=os.getenv('PRUVS_APNS_SANDBOX','false').lower()=='true'
    host='https://api.sandbox.push.apple.com' if sandbox else 'https://api.push.apple.com'
    signed=jwt.encode({'iss':os.environ['PRUVS_APNS_TEAM_ID'],'iat':int(time.time())},os.environ['PRUVS_APNS_KEY'].replace('\\n','\n'),algorithm='ES256',headers={'kid':os.environ['PRUVS_APNS_KEY_ID']})
    with httpx.Client(http2=True,timeout=12,follow_redirects=False) as client:
        result=client.post(host+'/3/device/'+sub['token'],headers={'authorization':'bearer '+signed,'apns-topic':sub['app_id'],'apns-push-type':'alert','apns-priority':'10','apns-expiration':str(int(time.time())+900),'apns-collapse-id':payload['tag']},json={'aps':{'alert':{'title':payload['title'],'body':payload['body']},'sound':'default'},**data})
        return result.status_code
