import React,{useState} from 'react';
import {getLanguage,t} from './i18n';

export const coordinate=value=>Number.isFinite(value)?value.toFixed(6):'—';

function decimal(text,limit){
  const value=text.trim().replace(',','.');
  return /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$/.test(value)&&Math.abs(Number(value))<=limit?Number(value):null;
}

export default function AdminReceiptLocation({row,onAssign,busy=false}){
  const ro=getLanguage()==='ro';
  const [editing,setEditing]=useState(false);
  const [lat,setLat]=useState(''),[lon,setLon]=useState('');
  const latitude=decimal(lat,90),longitude=decimal(lon,180);
  const valid=latitude!==null&&longitude!==null;
  const shared=Number.isFinite(row.latitude)&&Number.isFinite(row.longitude);
  const source=row.location_source==='admin'?(ro?'Adăugată ulterior de administrator':'Added later by an admin'):
    row.location_source==='manual'?(ro?'Editată manual':'Manually edited'):(ro?'Dispozitiv':'Device');
  return <section aria-label="GPS" style={{marginBlock:'1rem'}}>
    <strong>GPS</strong>
    {shared?<><span className="muted"> · {source}</span>
      <div className="row wrap" style={{fontVariantNumeric:'tabular-nums'}}>
        <span>{t('Latitude')} <bdi>{coordinate(row.latitude)}</bdi></span>
        <span>{t('Longitude')} <bdi>{coordinate(row.longitude)}</bdi></span>
      </div>
    </>:<>
      <span className="muted"> · {ro?'Locația nu a fost partajată':'Location not shared'}</span>
      {onAssign&&row.module==='split_bill'&&(!editing?
        <div><button type="button" disabled={busy} onClick={()=>setEditing(true)}>{ro?'Adaugă locația':'Add location'}</button></div>:
        <fieldset disabled={busy}>
          <legend>{ro?'Locația de pe bon':'Receipt location'} #{row.id}</legend>
          <div className="form-grid">
            <label>{t('Latitude')}<input value={lat} placeholder="44.426800" onChange={e=>setLat(e.target.value)}/></label>
            <label>{t('Longitude')}<input value={lon} placeholder="26.102500" onChange={e=>setLon(e.target.value)}/></label>
          </div>
          {lat&&lon&&!valid&&<p role="alert">{ro?'Verifică latitudinea (±90) și longitudinea (±180).':'Check latitude (±90) and longitude (±180).'}</p>}
          <p className="muted">{ro?'Verifică valorile. După salvare, locația nu poate fi înlocuită.':'Check the coordinates before saving. This location cannot be replaced.'}</p>
          <div className="row wrap">
            <button type="button" className="primary" disabled={!valid} onClick={()=>onAssign(row.id,{latitude,longitude})}>{ro?'Salvează locația':'Save location'}</button>
            <button type="button" onClick={()=>{setEditing(false);setLat('');setLon('')}}>{t('Cancel')}</button>
          </div>
        </fieldset>)}
    </>}
  </section>;
}
