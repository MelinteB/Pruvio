import {installNavigation} from './mobile-navigation.mjs';
import {registerPlugin} from '../../../mobile/capacitor/node_modules/@capacitor/core/dist/index.js';
const Share=registerPlugin('Share');
const Browser=registerPlugin('Browser');
const origin='https://pruvs.io';
const isApi=path=>/^\/(?:api\/v1(?:\/|$)|notifications-api(?:\/|$))/.test(path);
function apiUrl(value){
  const url=new URL(value,window.location.href);
  if(url.origin===origin&&isApi(url.pathname))return url.href;
  // Custom-scheme URL.origin is "null" in WebKit. Match scheme and host explicitly.
  if(url.protocol==='capacitor:'&&url.hostname==='pruvs.io'&&isApi(url.pathname))
    return origin+url.pathname+url.search;
  return null;
}
// Capacitor's native HTTP fetch/XHR implementation transports HTTPS requests
// including multipart uploads. Keep the WebView's local resources local.
const nativeFetch=window.fetch.bind(window);
window.fetch=(input,init)=>{
  const raw=typeof input==='string'||input instanceof URL?String(input):input.url;
  const remote=apiUrl(raw);
  if(!remote)return nativeFetch(input,init);
  if(input instanceof Request)return nativeFetch(new Request(remote,input),{...init,credentials:'include'});
  return nativeFetch(remote,{...init,credentials:'include'});
};
const open=XMLHttpRequest.prototype.open;
XMLHttpRequest.prototype.open=function(method,url,...rest){
  const remote=apiUrl(String(url));
  const result=open.call(this,method,remote||url,...rest);
  if(remote)this.withCredentials=true;
  return result;
};
const shareable=data=>!!data&&!data.files?.length&&!!(data.title||data.text||data.url);
try{
  Object.defineProperty(navigator,'canShare',{configurable:true,value:shareable});
  Object.defineProperty(navigator,'share',{configurable:true,value:async data=>{
    if(!shareable(data))throw new Error('File sharing is not available in this iOS preview.');
    await Share.share({title:data.title,text:data.text,url:data.url});
  }});
}catch{}
document.addEventListener('click',event=>{
  if(event.defaultPrevented)return;
  const a=event.target?.closest?.('a[href]');
  if(!a)return;
  const url=new URL(a.href,window.location.href);
  if(url.protocol==='https:'&&url.hostname!=='pruvs.io'){
    event.preventDefault();Browser.open({url:url.href}).catch(()=>{});
  }
});
// Camera permissions, secure native OAuth, authenticated file export and
// native push are device-test gates, not silently redirected to the website.

installNavigation();
