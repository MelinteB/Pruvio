import React,{useEffect,useState} from 'react';
import {Gift,Smartphone,Monitor,ShieldCheck,ImageIcon,Film} from 'lucide-react';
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
  program,merchantName,merchantLogo,headline,message,mediaUrl,mediaType,
  onMediaError,onMediaReady,mediaPending=false,gallery=[],showMovie=false,
}){
  const {t}=useBusinessLanguage();
  const [viewport,setViewport]=useState('phone');
  const [imageBroken,setImageBroken]=useState(false);
  const [logoBroken,setLogoBroken]=useState(false);
  useEffect(()=>setLogoBroken(false),[merchantLogo]);
  useEffect(()=>setImageBroken(false),[mediaUrl]);
  const campaignSlides=campaignMediaAssets({media_url:mediaUrl,media_type:mediaType},gallery);
  const hasMedia=campaignSlides.length>0;
  const video=hasMedia&&mediaType?.startsWith('video/');
  const mediaKind=video?t('Short video'):mediaType==='image/gif'?t('Animated GIF'):t('Image');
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
    <div className={'pruvs-core-preview-stage is-'+viewport}>
      <article className="pruvs-promo">
        {hasMedia&&!imageBroken?<div className="pruvs-campaign-creative">
          <span className="pruvs-core-preview-media-kind">
            {video?<Film size={13}/>:<ImageIcon size={13}/>} {mediaKind}
          </span>
          <CampaignGallery assets={campaignSlides} alt={title} translate={t} initialMediaUrl={showMovie?mediaUrl:undefined} mediaControls
            onMediaError={()=>{setImageBroken(true);onMediaError?.()}} onMediaReady={()=>onMediaReady?.()}/>
          <div className="pruvs-campaign-creative-overlay">
            <span className="pruvs-campaign-creative-kicker" style={{display:'inline-flex',alignItems:'center',gap:10,fontSize:14}}>{merchantLogo&&!logoBroken&&<img src={merchantLogo} alt="" onError={()=>setLogoBroken(true)} style={{width:48,height:48,objectFit:'contain',background:'#fff',borderRadius:8}}/>}{merchant}</span>
            <h3>{title}</h3>
            <p>{copy}</p>
          </div>
        </div>:<>
          {mediaUrl&&imageBroken?<div className="pruvs-core-preview-missing" role="alert">
            <ImageIcon size={23}/> {t('The selected image could not be loaded. Check the stored media URL.')}
          </div>:null}
          <small className="pruvs-promo-tag">{merchantLogo&&!logoBroken&&<img src={merchantLogo} alt="" onError={()=>setLogoBroken(true)} style={{width:48,height:48,objectFit:'contain',background:'#fff',borderRadius:8,verticalAlign:'middle',marginRight:8}}/>}{merchant}</small>
          <h3>{title}</h3><p>{copy}</p>
        </>}
        <div className="pruvs-promo-meta"><Gift size={16}/>
          {program?t('{count} qualifying receipts · Minimum {minimum} → {reward} reward',{count:program.stamps_required,minimum:amount(program.min_purchase_minor,program.currency),reward:amount(program.reward_minor,program.currency)})
            :t('Verified purchases earn loyalty rewards')}
        </div>
        <span className="pruvs-core-preview-cta">{t('See loyalty program')}</span>
      </article>
    </div>
    <div className="pruvs-core-preview-foot">
      <small aria-live="polite">{t(mediaPending?'The local image is previewed, but storage is not yet confirmed.':
        imageBroken?'Image preview failed — the campaign is not ready to publish.':
        'Same card layout, copy overlay and reward details used in Core.')}</small>
      <small>{t('Promotion remains a draft until you explicitly publish it.')}</small>
    </div>
  </aside>;
}
