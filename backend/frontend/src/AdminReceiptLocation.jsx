import React from 'react';
import {getLanguage,t} from './i18n';

export const coordinate=value=>Number.isFinite(value)?value.toFixed(6):'—';

export default function AdminReceiptLocation({row}){
  const ro=getLanguage()==='ro';
  const shared=Number.isFinite(row.latitude)&&Number.isFinite(row.longitude);
  return <section aria-label="GPS" style={{marginBlock:'1rem'}}>
    <strong>GPS</strong>
    {!shared?<span className="muted"> · {ro?'Locația nu a fost partajată':'Location not shared'}</span>:<>
      <span className="muted"> · {row.location_source==='manual'?(ro?'Editată manual':'Manually edited'):(ro?'Dispozitiv':'Device')}</span>
      <div className="row wrap" style={{fontVariantNumeric:'tabular-nums'}}>
        <span>{t('Latitude')} <bdi>{coordinate(row.latitude)}</bdi></span>
        <span>{t('Longitude')} <bdi>{coordinate(row.longitude)}</bdi></span>
      </div>
    </>}
  </section>;
}
