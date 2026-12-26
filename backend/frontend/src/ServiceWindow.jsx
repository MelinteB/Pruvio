import React, {useState} from 'react';
import {request} from './api';
import {getLanguage} from './i18n';

export default function ServiceWindow(){
  const ro=getLanguage()==='ro';
  const [data,setData]=useState(null);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState(false);
  async function refresh(){
    if(busy)return;
    setBusy(true);
    setError(false);
    setData(null);
    try{setData(await request('/admin/service-window'))}
    catch{setError(true)}
    finally{setBusy(false)}
  }
  return <section className="core-admin-card">
    <div className="core-admin-card-heading">
      <h3>{ro?'Performanța serviciului':'Service performance'}</h3>
      <button className="secondary" type="button" disabled={busy} onClick={refresh}>
        {busy?'…':ro?'Verifică acum':'Check now'}
      </button>
    </div>
    {error&&<p role="alert">{ro?'Date indisponibile.':'Service data unavailable.'}</p>}
    {data&&<>
      {data.enrollment&&<p role="status">
        <strong>{ro?'Înscrieri beta':'Beta registration'}</strong>{' · '}
        {data.enrollment.mode==='invite'
          ? (ro?'Adrese invitate':'Invited addresses')+' '+data.enrollment.invited+' / '+data.enrollment.limit
          : data.enrollment.mode==='invalid'?(ro?'Configurare invalidă. Înscrieri oprite.':'Invalid settings. Registration paused.')
          : data.enrollment.mode==='paused'?(ro?'Închise temporar':'Paused'):(ro?'Dezvoltare locală':'Local development')}
      </p>}
      <p className="core-admin-muted">{ro?'Procesul curent':'Current worker'} · {data.seconds} s · {ro?'maximum':'up to'} {data.limit} {ro?'cereri pe categorie':'requests per category'}</p>
      <div className="core-admin-table-scroll"><table className="core-admin-table">
        <thead><tr>{(ro?['Categorie','Cereri','Succes','Erori 5xx','Refuzate','P95 succes']:['Category','Requests','Success','5xx errors','Busy refusals','Success p95']).map(label=><th key={label} scope="col">{label}</th>)}</tr></thead>
        <tbody>{['api','uploads'].map(key=>{
          const row=data[key];
          return <tr key={key}><th scope="row">{key==='api'?'API':ro?'Bonuri':'Receipt uploads'}</th>
            <td>{row.requests}</td><td>{row.successes}</td><td>{row.errors}</td><td>{row.refused}</td>
            <td>{row.p95_ms==null?'—':row.p95_ms+' ms'}</td></tr>
        })}</tbody>
      </table></div>
      <small>{ro?'Refuzurile sunt incluse în erorile 5xx. Timpul măsoară răspunsul serverului.':'Busy refusals are included in 5xx errors. Timing measures server response, including review prompts.'}</small>
    </>}
  </section>;
}
