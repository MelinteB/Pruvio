import React,{useEffect,useState} from 'react';
import CampaignWidget from '../../shared_ui/CampaignWidget.jsx';
import '../../frontend/src/panorama.css';
import {Gift,Smartphone,Monitor,ShieldCheck,Film,Trash2} from 'lucide-react';
import {useBusinessLanguage} from './i18n.jsx';
// Share the *actual Core campaign card CSS*, rather than maintaining visual copies.
import '../../frontend/src/promotions-preview.css';
import '../../frontend/src/campaign-creative.css';
import '../../frontend/src/campaign-creative-v7162.css';
import '../../frontend/src/campaign-carousel.css';
import '../../shared_ui/pruvs-campaign-card-2027.css';
import './core-promotion-preview.css';
import CampaignGallery,{campaignMediaAssets} from './CampaignGallery.jsx';

const amount=(minor,currency)=>`${(Number(minor||0)/100).toFixed(2)} ${currency||'RON'}`;

/**
 * Non-interactive, merchant-owned Core preview.
 * Structure and classes mirror frontend/src/PromotionsPreview.jsx and
 * frontend/src/CampaignCreative.jsx. No promotion is published here.
 */
export default function CorePromotionPreview({
  storeName,storeAddress,onRemove,onRemoveLogo,locked=false,program,merchantName,merchantLogo,headline,message,mediaUrl,mediaType,
  onMediaError,onMediaReady,mediaPending=false,gallery=[],showMovie=false,
}){
  const {t,language}=useBusinessLanguage();
  const label=(en,ro)=>language==='ro'?ro:en;
  const [viewport,setViewport]=useState('phone');
  const [surface,setSurface]=useState('home');
  const [selected,select]=useState('');
  const [selection,advance]=useState(0);
  const [failed,setFailed]=useState([]);
  const campaignSlides=campaignMediaAssets({media_url:mediaUrl,media_type:mediaType},gallery);
  const signature=JSON.stringify(campaignSlides.map(a=>[a.media_url,a.media_type]));
  useEffect(()=>{setFailed([]);select('')},[signature]);
  useEffect(()=>{if(showMovie)select(mediaUrl)},[showMovie,mediaUrl]);
  function broken(url){
    setFailed(previous=>previous.includes(url)?previous:[...previous,url]);
    onMediaError?.(url);
  }
  const imageBroken=failed.length>0;
  const initial=selected||(showMovie?mediaUrl:undefined);
  const title=headline?.trim()||t('Your campaign headline');
  const copy=message?.trim()||t('Your approved campaign message will appear here, exactly as customers will read it.');
  const merchant=merchantName?.trim()||t('Your business');
  return <aside className="pruvs-core-preview" aria-label={t('Live Core offer card preview')}>
    <div className="pruvs-core-preview-head">
      <div><div className="pruvs-core-preview-eyebrow">{t('Customer experience')}</div>
        <h3>{t('Live Core preview')}</h3>
        <p>{t('This is how your offer card will appear in Pruvs Core.')}</p></div>
      <span className="pruvs-core-preview-draft"><ShieldCheck size={13}/> {t('Preview only')}</span>
    </div>
    <div className="pruvs-core-preview-controls" role="group" aria-label={t('Preview screen size')}>
      <button type="button" className={viewport==='phone'?'selected':''}
        aria-pressed={viewport==='phone'} onClick={()=>setViewport('phone')}>
        <Smartphone size={15}/> {t('Mobile')}
      </button>
      <button type="button" className={viewport==='desktop'?'selected':''}
        aria-pressed={viewport==='desktop'} onClick={()=>setViewport('desktop')}>
        <Monitor size={15}/> {t('Desktop')}
      </button>
    </div>
    <div className="pruvs-core-preview-controls" role="group" aria-label={label('Placement','Afișare')}>
      {Object.entries({home:label('Home','Acasă'),rewards:label('Rewards','Recompense'),full:label('Full card','Card complet'),compact:label('Compact','Compact')}).map(([id,name])=>
        <button type="button" key={id} aria-pressed={surface===id} className={surface===id?'selected':''} onClick={()=>setSurface(id)}>{name}</button>)}
    </div>
    <div className={'pruvs-core-preview-stage is-'+viewport}>
      {surface==='home'||surface==='rewards'?<div className="home-dashboard-v2">
        <CampaignWidget key={signature+selection} campaign={{...program,merchant_name:merchant,store_name:storeName,merchant_logo_url:merchantLogo,headline:title}}
          translate={t} assets={campaignSlides} initialMediaUrl={initial} onFailure={broken} onReady={onMediaReady}>
          <button type="button" className="program-link" disabled>{surface==='home'?label('View offer','Vezi oferta'):label('Join promoted program','Înscrie-te în program')}</button>
          <details><summary>{label('Details','Detalii')}</summary><div className="feature-details"><p>{copy}</p>{storeAddress&&<p>{storeAddress}</p>}</div></details>
        </CampaignWidget>
      </div>:<article className="pruvs-promo">
        {campaignSlides.length?<div className={'pruvs-campaign-creative'+(surface==='compact'?' pruvs-campaign-creative-compact':'')}>
          <CampaignGallery key={selection} assets={campaignSlides} alt={title} translate={t} initialMediaUrl={initial} mediaControls
            onMediaError={event=>broken(event.target.src)} onMediaReady={onMediaReady}/>
          <div className="pruvs-campaign-creative-overlay">
            <span className="pruvs-campaign-creative-kicker">PRUVS · {merchant}</span>
            <h3>{storeName?storeName+' · '+title:title}</h3><p>{copy}</p>
          </div>
          {storeAddress&&<span className="pruvs-campaign-location-link">{label('Visit location','Vezi locația')}</span>}
        </div>:<><small>{merchant}</small><h3>{title}</h3><p>{copy}</p></>}
        {program&&<div className="pruvs-promo-meta"><Gift size={16}/>
          {t('{count} qualifying receipts · Minimum {minimum} → {reward} reward',{count:program.stamps_required,minimum:amount(program.min_purchase_minor,program.currency),reward:amount(program.reward_minor,program.currency)})}
        </div>}
      </article>}
    </div>
    <div className="studio-assets">
      {campaignSlides.map((asset,i)=>{
        const video=asset.media_type.startsWith('video/');
        const name=video?t('Short video'):asset.media_type==='image/gif'?t('Animated GIF'):t('Picture')+' '+(i+1);
        return <div key={asset.media_url}>
          <button type="button" onClick={()=>{select(asset.media_url);advance(n=>n+1)}}>
            {video?<Film size={19}/>:<img src={asset.media_url} alt="" onError={()=>broken(asset.media_url)}/>}
            {name} {failed.includes(asset.media_url)&&label('· Failed','· Eroare')}
          </button>
          {onRemove&&<button type="button" disabled={locked} aria-label={label('Remove ','Elimină ')+name} onClick={()=>onRemove(asset)}><Trash2 size={16}/></button>}
        </div>;
      })}
      {merchantLogo&&onRemoveLogo&&<button type="button" disabled={locked} onClick={onRemoveLogo}>{t('Remove logo')}</button>}
    </div>
    {onRemove&&gallery.length>0&&mediaType?.startsWith('video/')&&<small>{label('Removing a photo also clears the movie made from it. Removing only the movie keeps all photos.','Dacă elimini o fotografie, se elimină și filmul creat din ea. Dacă elimini doar filmul, păstrezi fotografiile.')}</small>}
    <div className="pruvs-core-preview-foot">
      <small aria-live="polite">{t(mediaPending?'The local image is previewed, but storage is not yet confirmed.':
        imageBroken?'Image preview failed — the campaign is not ready to publish.':
        'Same card layout, copy overlay and reward details used in Core.')}</small>
      <small>{t('Promotion remains a draft until you explicitly publish it.')}</small>
    </div>
  </aside>;
}
