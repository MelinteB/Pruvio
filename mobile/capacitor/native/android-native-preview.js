import {installNavigation} from './mobile-navigation.mjs';
import {registerPlugin} from '../../../mobile/capacitor/node_modules/@capacitor/core/dist/index.js';
if(globalThis.Capacitor?.getPlatform?.()==='android') globalThis.pruvsReceiptSaver=registerPlugin('ReceiptSaver');
const App=registerPlugin('App');
const Share=registerPlugin('Share');
// Native sharing of invitation links, preserving the public HTTPS link.
const shareable=data=>!!data && !data.files?.length && !!(data.title||data.text||data.url);
try {
  Object.defineProperty(navigator,'canShare',{configurable:true,value:shareable});
  Object.defineProperty(navigator,'share',{configurable:true,value:async data=>{
    if(!shareable(data))throw new Error('File sharing is not available in this Android preview.');
    await Share.share({title:data.title,text:data.text,url:data.url});
  }});
} catch { /* The original browser capability/fallback remains available. */ }
App.addListener('backButton',({canGoBack})=>{
  if(canGoBack)window.history.back();
  else App.exitApp();
}).catch(()=>{});

installNavigation();
