import {t} from './i18n';
import React from 'react';
import './social-auth-options.css';

const METHODS = [
  {id:'google',name:'Google',mark:'G',hint:'Google Account'},
  {id:'linkedin',name:'LinkedIn',mark:'in',hint:'LinkedIn account'},
  {id:'facebook',name:'Facebook',mark:'f',hint:'Facebook account'},
  {id:'yahoo',name:'Yahoo',mark:'Y',hint:'Yahoo account'},
  {id:'tiktok',name:'TikTok',mark:'T',hint:'TikTok account'},

];
const MODE_TEXT = {login:'Continue with',register:'Sign up with',link:'Connect'};
function internalPath(value) {
  return typeof value==='string' && value.startsWith('/') && !value.startsWith('//')
    && !value.includes('\\') ? value : '/';
}
export default function SocialAuthOptions({
  providers=[], loading=false, mode='login', next='/', linked=[]
}) {
  const byId=new Map((providers||[]).map(p=>[p.id,p]));
  const existing=new Set(linked);
  const available=METHODS.filter(p=>!loading && !existing.has(p.id) && byId.get(p.id)?.enabled===true);
  if(!available.length) return null;
  // “Setup required” methods are omitted until the server enables them.
  return <section className="pruvs-social-auth" aria-label={t('Manage sign-in methods')}>
    <div className="pruvs-social-auth-grid">
      {available.map(provider=>{
        const label=t(MODE_TEXT[mode])+' '+provider.name;
        const url='/api/v1/auth/social/'+encodeURIComponent(provider.id)+'/start?mode='+
          encodeURIComponent(mode)+(mode==='link'?'':'&next='+encodeURIComponent(internalPath(next)));
        return <a href={url} key={provider.id} className="pruvs-social-method">
          <span className={'pruvs-social-symbol provider-'+provider.id} aria-hidden="true">{provider.mark}</span>
          <strong>{label}</strong>
        </a>;
      })}
    </div>
  </section>;
}
