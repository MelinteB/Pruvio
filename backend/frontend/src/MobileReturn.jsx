import React,{useEffect,useState} from 'react';
import {Link,useLocation,useNavigate} from 'react-router-dom';
import {send,request} from './api';
import {useApp,Message} from './common';

export default function MobileReturn(){
  const {user,language,logout}=useApp();
  const navigate=useNavigate();
  const ro=language==='ro';
  const params=new URLSearchParams(useLocation().search);
  const state=params.get('state'),app=params.get('app');
  const [busy,setBusy]=useState(false),[error,setError]=useState(false),[href,setHref]=useState('');
  const valid=/^[0-9a-f]{64}$/.test(state||'')&&['io.pruvs.core','io.pruvs.core.qa'].includes(app);
  const [matches,setMatches]=useState(null);
  useEffect(()=>{
    let active=true;setMatches(null);
    if(valid)request('/mobile/check?'+new URLSearchParams({state})).then(data=>{if(active)setMatches(data.matches===true)}).catch(()=>{if(active)setError(true)});
    return()=>{active=false};
  },[state,valid,user.id]);
  async function switchAccount(){
    if(busy)return;
    setBusy(true);
    try{await logout();navigate('/login?'+new URLSearchParams({next:'/mobile-return?'+new URLSearchParams({state,app})}),{replace:true});}
    catch{setError(true)}finally{setBusy(false)}
  }
  async function approve(){
    if(!valid||busy||href||matches!==true)return;
    setBusy(true);
    try{
      const data=await send('/mobile/approve',{state});
      if(!/^[A-Za-z0-9_-]{43}$/.test(data?.code||''))throw Error();
      const target=app+'://auth/complete#'+new URLSearchParams({state,code:data.code});
      setHref(target);
      window.location.assign(target);
    }catch{setError(true)}
    finally{setBusy(false)}
  }
  return <section className="panel auth-card">
    <h1>{ro?'Continuă în Pruvs':'Continue in Pruvs'}</h1>
    {!valid||error?<Message error={ro?'Reia autentificarea din aplicația Pruvs.':'Restart sign-in from the Pruvs app.'}/>:
      <><strong>{user.email||user.username}</strong>
      <p>{ro?'Continuă doar dacă ai început autentificarea în aplicația Pruvs de pe acest dispozitiv.':'Continue only if you started signing in from the Pruvs app on this device.'}</p>
      {matches===false&&<Message error={ro?'Acest cont nu corespunde adresei alese în aplicație. Schimbă contul.':'This is not the Pruvs email selected in the app. Switch accounts.'}/>}
      {matches===null&&<p role="status">{ro?'Verificăm contul…':'Checking account…'}</p>}
      {!href&&<button type="button" className="secondary full" disabled={busy} onClick={switchAccount}>{ro?'Schimbă contul':'Use another account'}</button>}
      {href?<a className="primary full" href={href}>{ro?'Deschide aplicația':'Open the app'}</a>:
        <button type="button" className="primary full" disabled={busy||matches!==true} onClick={approve}>{ro?'Confirmă și deschide Pruvs':'Confirm and open Pruvs'}</button>}</>}
    <Link to="/">{ro?'Renunță':'Cancel'}</Link>
  </section>;
}
