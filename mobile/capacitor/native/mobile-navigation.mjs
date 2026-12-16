// Keep first-party Core pages in the locally bundled router. Never map a
// production receipt/invitation to a staging account or transmit its token.
const paths=/^\/(?:login|register|reset|reset-password|password-reset|join|bills|projects|history|expenses|rewards|upload|receipt|bill|subscription|account|inbox|notifications|support|terms|privacy)(?:\/[^/]*)?\/?$/;
const coreHost=new Set(['pruvs.io','pruvs-core-staging.onrender.com']);
export function routeLink(raw,location){
  let u;try{u=new URL(raw,location.href)}catch{return null}
  if(!['https:','capacitor:'].includes(u.protocol)||!coreHost.has(u.hostname)||u.username||u.password||u.port)return null;
  if(u.pathname!=='/'&&!paths.test(u.pathname))return null;
  if(u.hostname!==location.hostname)return {blocked:true};
  return {path:u.pathname+u.search+u.hash};
}
export function installNavigation(win=window){
  const navigate=result=>{
    if(result.blocked){win.alert(document.documentElement.lang==='ro'?'Acest link aparține altui mediu Pruvs.':'This link belongs to a different Pruvs environment.');return;}
    // BrowserRouter reads the local URL and preserves history.
    win.history.pushState(null,'',result.path);
    win.dispatchEvent(new PopStateEvent('popstate'));
  };
  document.addEventListener('click',event=>{
    if(event.defaultPrevented||event.button!==0||event.metaKey||event.ctrlKey||event.shiftKey||event.altKey)return;
    const a=event.target?.closest?.('a[href]');if(!a||a.hasAttribute('download'))return;
    const route=routeLink(a.href,win.location);
    if(!route)return;
    // Normal React Router links already navigate locally; intercept explicit
    // external-window links and absolute first-party links.
    const raw=a.getAttribute('href')||'';
    if(a.target!=='_blank'&&!/^https?:\/\//i.test(raw))return;
    event.preventDefault();event.stopImmediatePropagation();navigate(route);
  },true);
  const oldOpen=win.open.bind(win);
  win.open=(url,...args)=>{
    const route=url&&routeLink(String(url),win.location);
    if(route){navigate(route);return null;}
    return oldOpen(url,...args);
  };
}
