import React from 'react';
import {MapPin,ExternalLink} from 'lucide-react';
import './campaign-creative.css';
import CampaignGallery,{campaignMediaAssets} from './CampaignGallery.jsx';
import {t} from './i18n';
import './campaign-creative-v7162.css';

/** The R2 asset stays separate from campaign copy; overlay avoids editing private assets. */
export function hasCampaignCreative(p){
  const usable=asset=>Boolean(asset?.media_url&&/^https:\/\//i.test(asset.media_url)&&
    (asset.media_type?.startsWith('image/')||asset.media_type?.startsWith('video/')));
  return campaignMediaAssets(p,p?.gallery).some(usable);
}

export default function CampaignCreative({promotion:p,compact=false}){
  if(!hasCampaignCreative(p))return null;
  const campaignSlides=campaignMediaAssets(p,p.gallery).filter(asset=>/^https:\/\//i.test(asset.media_url));
  const locationQuery=encodeURIComponent([p.store_name||p.merchant_name,p.store_address].filter(Boolean).join(', '));
  const mapsUrl='https://www.google.com/maps/search/?api=1&query='+locationQuery+
     (p.google_place_id?'&query_place_id='+encodeURIComponent(p.google_place_id):'');
  return <div className={'pruvs-campaign-creative'+(compact?' pruvs-campaign-creative-compact':'')}>
    <CampaignGallery assets={campaignSlides} alt={p.headline} translate={t}/>
    <div className="pruvs-campaign-creative-overlay">
      <span className="pruvs-campaign-creative-kicker">{t("PRUVS ·")} {p.merchant_name}</span>
      <h3>{p.store_name?`${p.store_name} · ${p.headline}`:p.headline}</h3>
      <p>{p.message}</p>
    </div>
    {(p.google_place_id||p.store_address)&&<a className="pruvs-campaign-location-link" href={mapsUrl}
      target="_blank" rel="noopener noreferrer" aria-label={'Open '+(p.store_name||p.merchant_name||'location')+' in Google Maps'}>
      <MapPin size={15}/> {t("Visit location")} <ExternalLink size={13}/></a>}
  </div>;
}
