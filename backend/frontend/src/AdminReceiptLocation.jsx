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
  const previous=shared?{latitude:row.latitude,longitude:row.longitude,source:row.location_source}:null;
  const unchanged=shared&&valid&&Number(latitude.toFixed(6))===row.latitude&&Number(longitude.toFixed(6))===row.longitude;
  function begin(){
    setLat(shared?coordinate(row.latitude):'');
    setLon(shared?coordinate(row.longitude):'');
    setEditing(true);
  }
  const source=row.location_source==='admin'?(ro?'Adăugată ulterior de administrator':'Added later by an admin'):
    row.location_source==='manual'?(ro?'Editată manual':'Manually edited'):(ro?'Dispozitiv':'Device');
  return <section aria-label="GPS" style={{marginBlock:'1rem'}}>
    <strong>GPS</strong>
    {shared?<><span className="muted"> · {source}</span>
      <div className="row wrap" style={{fontVariantNumeric:'tabular-nums'}}>
        <span>{t('Latitude')} <bdi>{coordinate(row.latitude)}</bdi></span>
        <span>{t('Longitude')} <bdi>{coordinate(row.longitude)}</bdi></span>
      </div>
    </>:
      <span className="muted"> · {ro?'Locația nu a fost partajată':'Location not shared'}</span>}
      {onAssign&&(!shared||row.can_correct_location===true)&&row.module==='split_bill'&&(!editing?
        <div><button type="button" disabled={busy} onClick={begin}>{shared?(ro?'Editează locația':'Edit location'):ro?'Adaugă locația':'Add location'}</button></div>:
        <fieldset disabled={busy}>
          <legend>{ro?'Locația de pe bon':'Receipt location'} #{row.id}</legend>
          <div className="form-grid">
            <label>{t('Latitude')}<input value={lat} placeholder="44.426800" onChange={e=>setLat(e.target.value)}/></label>
            <label>{t('Longitude')}<input value={lon} placeholder="26.102500" onChange={e=>setLon(e.target.value)}/></label>
          </div>
          {lat&&lon&&!valid&&<p role="alert">{ro?'Verifică latitudinea (±90) și longitudinea (±180).':'Check latitude (±90) and longitude (±180).'}</p>}
          <p className="muted">{ro?'Verifică locația înainte de salvare. Distanța până la comerciant se verifică în continuare.':'Check the coordinates before saving. The merchant distance limit still applies.'}</p>
          <div className="row wrap">
            <button type="button" className="primary" disabled={!valid||unchanged} onClick={()=>onAssign(row.id,{latitude,longitude,...(shared?{previous}:{})})}>{ro?'Salvează locația':'Save location'}</button>
            <button type="button" onClick={()=>{setEditing(false);setLat('');setLon('')}}>{t('Cancel')}</button>
          </div>
        </fieldset>)}
  </section>;
}
