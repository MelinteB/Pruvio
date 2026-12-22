import React, {useEffect, useRef, useState} from 'react';
import {useBusinessLanguage} from './i18n.jsx';
import {Megaphone, Ticket, CheckCircle2, Sparkles, ImagePlus, Film, WandSparkles} from 'lucide-react';
import InlineError from './InlineError.jsx';
import {canGenerateGalleryPicture,importGalleryPhotos} from './campaignGalleryFlow.js';
import './promotion-console.css';
import './promo-v06.css';
import {QRCodeSVG} from 'qrcode.react';
import CorePromotionPreview from './CorePromotionPreview.jsx';
import CampaignLibrary from './CampaignLibrary.jsx';
import './studio-2027.css';
const API = (import.meta.env.VITE_API_BASE || '').replace(/\/$/, '');
export function predefinedCampaignBrief(program,language='en'){
  const title=String(program?.title||'this published loyalty program').trim();
  if(language==='ro')return 'Prezintă programul de fidelitate „'+title+'” și invită clienții să participe. '+
    'Scrie un titlu concis și un mesaj clar în limba română. '+
    'Explică faptul că numai cumpărăturile eligibile confirmate de comerciant aduc ștampile. '+
    'Când este încărcată o fotografie, produsul sau scena vizibilă trebuie să fie subiectul principal al textului și al materialului vizual. '+
    'Păstrează fotografia originală în materialul final. '+
    'Folosește un îndemn clar la acțiune și, dacă sunt selectate mai multe fotografii, creează o poveste verticală de aproximativ 6 secunde care le folosește pe toate. '+
    'Respectă valoarea recompensei, numărul de cumpărături și suma minimă exact așa cum sunt configurate.';
  return 'Introduce "'+title+'" to customers and invite them to participate. '+
    'Write an appealing, concise campaign headline and a clear message. '+
    'Explain that only merchant-verified qualifying purchases count toward the reward. '+
    'When an image is uploaded, make its visible product or scene the central subject '+
    'of the headline, message and creative direction. Preserve that original photo '+
    'in the finished creative rather than replacing it with an unrelated background. '+
    'Use a clear call to action and, when multiple photos are selected, '+
    'create an approximately six-second vertical story that uses every photo. Keep the benefits accurate and avoid suggesting '+
    'any different minimum purchase, number of visits or reward value.';
}
async function call(path,token,body,method){
  const response=await fetch(API+path,{method:body===undefined?'GET':(method||'POST'),headers:{'Content-Type':'application/json',Authorization:'Bearer '+token},...(body===undefined?{}:{body:JSON.stringify(body)})});
  const data=await response.json().catch(()=>({}));
  if(!response.ok){
    const detail=data.detail;
    const field=Array.isArray(detail)?detail.find(item=>Array.isArray(item.loc)&&item.loc[0]==='body')?.loc?.[1]:null;
    const safeField=['headline','message','gallery_keys','motion_storyboard','format','media_type','merchant_logo_key','program_id','duration_days'].includes(field)?field:null;
    const error=new Error(typeof detail==='string'?detail:(typeof detail?.message==='string'?detail.message:safeField?'Invalid campaign field: '+safeField:response.status>=500?'Campaign service is temporarily unavailable. Please try again.':'Operation failed ('+response.status+')'));
    error.status=response.status;
    error.payload=detail&&typeof detail==='object'?detail:null;
    if(typeof detail?.code==='string')error.code=detail.code;
    throw error;
  }
  return data;
}
export default function PromotionConsole({token,programs,stores=[],merchantName='',locale='en',mode='promotions',initialView='studio',initialProgramId='',canManage=true,onOpenLoyalty,focusCampaignId='',onCampaignFocusHandled}){
  const {t}=useBusinessLanguage();
  const [logo,setLogo]=useState(null),[logoBusy,setLogoBusy]=useState(false);
  const [previewMovie,setPreviewMovie]=useState(false);
  const [previewRevision,reloadPreview]=useState(0);
  const refreshVersion=useRef(0);
  async function uploadLogo(file){
    if(!file||logoBusy)return;
    setLogoBusy(true);setError('');
    try{
      const form=new FormData();form.append('file',file);
      const response=await fetch(API+'/v1/merchant/promotions/logo/upload',{method:'POST',headers:{Authorization:'Bearer '+token},body:form});
      const data=await response.json();
      if(!response.ok||!data.media_key||!data.media_url)throw new Error(typeof data.detail==='string'?data.detail:t('Logo upload failed'));
      setLogo(data);
    }catch(e){setError(e.message)}finally{setLogoBusy(false)}
  }
  const lastDefaultBrief=useRef('');
  const lastBriefProgram=useRef('');
  const [list,setList]=useState([]),[programId,setProgramId]=useState(initialProgramId),[headline,setHeadline]=useState(''),[message,setMessage]=useState(''),[mediaUrl,setMediaUrl]=useState(''),[mediaType,setMediaType]=useState('image/jpeg'),[days,setDays]=useState(14),[amount,setAmount]=useState(''),[code,setCode]=useState(null),[busy,setBusy]=useState(false),[error,setError]=useState(''),[notice,setNotice]=useState('');
  const [editedGoal,setGoal]=useState(null),[editedAudience,setAudience]=useState(null),
    [tone,setTone]=useState('friendly'),[creativeFormat,setCreativeFormat]=useState('png'),
    [watermark,setWatermark]=useState('Pruvs Business'),[artworkKey,setArtworkKey]=useState(''),[renderedKey,setRenderedKey]=useState(''),
    [draftPreview,setDraftPreview]=useState(null),[aiBusy,setAiBusy]=useState(false),[assetBusy,setAssetBusy]=useState(false),[aiReadiness,setAiReadiness]=useState(null);
  const [creativeInstructions,setCreativeInstructions]=useState('');
  const [studioStep,setStudioStep]=useState(1),[aiProgress,setAiProgress]=useState(null);
  const aiProgressTimer=useRef(null),previewRef=useRef(null);
  const [skillId,setSkillId]=useState('loyalty');
  const skills=[{"id":"restaurant","en":"Restaurant & Café","ro":"Restaurant și cafenea","briefEn":"Focus on the visible food, ambience and repeat visits.","briefRo":"Evidențiază preparatele, atmosfera și revenirea clienților."},{"id":"retail","en":"Product showcase","ro":"Prezentare produse","briefEn":"Focus on actual visible products and their appeal.","briefRo":"Evidențiază produsele vizibile și atractivitatea lor."},{"id":"loyalty","en":"Repeat visits","ro":"Vizite repetate","briefEn":"Encourage regular customers to return.","briefRo":"Încurajează clienții fideli să revină."},{"id":"welcome","en":"New customer welcome","ro":"Clienți noi","briefEn":"Invite new customers to discover the location.","briefRo":"Invită clienții noi să descopere locația."},{"id":"seasonal","en":"Seasonal campaign","ro":"Campanie sezonieră","briefEn":"Use the season as context without inventing offers or dates.","briefRo":"Folosește sezonul ca temă fără a inventa oferte sau date."},{"id":"quiet_hours","en":"Quiet-hour traffic","ro":"Intervale liniștite","briefEn":"Encourage visits at merchant-specified times without inventing schedules.","briefRo":"Încurajează vizitele la orele indicate de comerciant."},{"id":"winback","en":"Customer win-back","ro":"Reactivare clienți","briefEn":"Warmly invite past customers to return.","briefRo":"Invită cu căldură foștii clienți să revină."},{"id":"premium","en":"Premium brand","ro":"Marcă premium","briefEn":"Use understated copy and restrained visual direction.","briefRo":"Folosește un mesaj elegant și o direcție vizuală discretă."},{"id":"story","en":"Multi-photo story","ro":"Poveste în imagini","briefEn":"Create a coherent visual narrative from the selected photos.","briefRo":"Construiește o poveste vizuală coerentă din fotografiile alese."}];
  const [gallery,setGallery]=useState([]);
  const [websiteUrl,setWebsiteUrl]=useState(''),[websiteCandidates,setWebsiteCandidates]=useState([]),[websiteBusy,setWebsiteBusy]=useState(false),[selectedWebsiteImages,setSelectedWebsiteImages]=useState([]);
  const [imageOrigin,setImageOrigin]=useState(''); // upload | ai | empty
  const [renderedSignature,setRenderedSignature]=useState('');
  const [editingPromotionId,setEditingPromotionId]=useState('');
  const [workspaceView,setWorkspaceView]=useState(initialView);
  const [localMediaPreview,setLocalMediaPreview]=useState('');
  const [uploadPending,setUploadPending]=useState(false);
  const [mediaPreviewError,setMediaPreviewError]=useState(false);
  const [quota,setQuota]=useState(null),[aiProfile,setAiProfile]=useState(null);
  const goal=editedGoal??t('Encourage loyal customers to return');
  const audience=editedAudience??t('Local regular customers');
  useEffect(()=>()=>{if(localMediaPreview)URL.revokeObjectURL(localMediaPreview)},[localMediaPreview]);
  useEffect(()=>()=>{if(aiProgressTimer.current)clearInterval(aiProgressTimer.current)},[]);
  function beginAIProgress(label){
    if(aiProgressTimer.current)clearInterval(aiProgressTimer.current);
    const started=Date.now();setAiProgress({label,percent:4});
    aiProgressTimer.current=setInterval(()=>{
      const elapsed=Date.now()-started;
      const estimated=Math.min(92,Math.floor(8+84*(1-Math.exp(-elapsed/26000))));
      setAiProgress(current=>current?{...current,percent:Math.max(current.percent,estimated)}:current);
    },450);
  }
  function finishAIProgress(){
    if(aiProgressTimer.current)clearInterval(aiProgressTimer.current);
    // This cleanup also runs on failure. Only the result or error signals completion.
    aiProgressTimer.current=null;
    setAiProgress(null);
  }
  const hasValidCopy=headline.trim().length>=5&&headline.trim().length<=100&&message.trim().length>=10&&message.trim().length<=500;
  function advanceStudio(){
    if(studioStep===1&&!programId){setError('Choose a published loyalty program before continuing.');return;}
    if(studioStep===3&&!hasValidCopy){setError('Review the campaign headline and message before opening the final preview.');return;}
    setError('');setStudioStep(current=>Math.min(4,current+1));
    requestAnimationFrame(()=>document.getElementById('pruvs-business-campaign-workspace')?.scrollIntoView?.({behavior:'smooth',block:'start'}));
  }
  function testCampaignPreview(){
    if(mediaCannotSave){setError(t('Check the media before saving. Retry the preview or remove the affected file.'));return;}
    if(!headline.trim()||!message.trim()){setError('Add a campaign title and message before testing this preview.');return;}
    setError('');setNotice('This is the customer view in Pruvs Core. Testing the preview does not publish the campaign.');
    previewRef.current?.scrollIntoView?.({behavior:'smooth',block:'center'});previewRef.current?.focus?.();
  }
  const published=programs.filter(p=>p.status==='published');
  const currentProgram=programs.find(p=>p.id===programId);
  const programLocationName=p=>stores.find(s=>s.id===p.store_id)?.name||p.store_name||t('Location not found');
  const programDisplayName=p=>`${programLocationName(p)} · ${p.title}`;
  const displayedMediaUrl=mediaUrl||localMediaPreview;
  const mediaCannotSave=uploadPending||mediaPreviewError;
  const targetMediaType={png:'image/png',gif:'image/gif',mp4:'video/mp4',gallery:'image/jpeg'}[creativeFormat];
  const renderSignature=[creativeFormat,headline.trim(),watermark.trim()].join('|');
  const mediaNeedsRendering=Boolean(creativeFormat!=='gallery'&&artworkKey&&mediaUrl&&(
    mediaType!==targetMediaType||renderedSignature!==renderSignature));
  function editStoryCopy(update,value){
    if(gallery.length&&mediaType?.startsWith('video/')){
      applyGallery(gallery);
      setNotice(t('Text changed. Recreate the movie to update its captions.'));
    }
    update(value);
  }
  function resetMedia(){
    setPreviewMovie(false);setGallery([]);
    setArtworkKey('');setRenderedKey('');setMediaUrl('');setMediaType('image/jpeg');
    setLocalMediaPreview('');setUploadPending(false);setMediaPreviewError(false);
    setImageOrigin('');setRenderedSignature('');
  }
  function removeMedia(){resetMedia();setError('');setNotice('Picture removed. You may save a text-only promotion.')}
  function editPromotion(p,copy=false){
    if(p.status!=='draft'&&!copy)return;
    setWorkspaceView('studio');setStudioStep(1);
    document.getElementById('pruvs-business-campaign-workspace')?.scrollIntoView?.({behavior:'smooth',block:'start'});
    setEditingPromotionId(copy?'':p.id);
    setLogo(!copy&&p.merchant_logo_key?{media_key:p.merchant_logo_key,media_url:p.merchant_logo_url}:null);
    setProgramId(p.program_id);setHeadline(p.headline);setMessage(p.message);
    setDays(p.duration_days||14);setDraftPreview(null);resetMedia();
    setCreativeFormat(p.media_type==='image/gif'?'gif':p.media_type==='video/mp4'?'mp4':'png');
    setMediaUrl(copy?'':p.media_url||'');setMediaType(p.media_type||'image/jpeg');
    const assets=copy?[]:(p.media_assets||[]);
    const source=assets.find(a=>a.asset_kind==='source');
    const render=assets.find(a=>a.asset_kind==='render');
    setArtworkKey(source?.media_key||'');setRenderedKey(render?.media_key||'');
    if(!copy&&p.gallery?.length){
      setGallery(p.gallery);setArtworkKey('');setImageOrigin('upload');
      setCreativeFormat('gallery');
    }
    else if(source)setImageOrigin('upload');
    setError('');
    setNotice(copy?'Copied into a new draft. Add or replace artwork before saving.':'Editing existing draft. Save changes before publishing.');
  }
  async function generateDraft(){
    if(uploadPending||mediaPreviewError){
      setError('Finish uploading the campaign picture successfully before generating AI copy from it.');return;
    }
    if(!programId||goal.trim().length<8||goal.trim().length>300||audience.trim().length<3||
      !Number.isInteger(Number(days))||Number(days)<1||Number(days)>90){
      setError(t('Check the program, goal (8–300 characters), audience (at least 3) and duration (1–90 days).'));return;
    }
    setAiBusy(true);beginAIProgress(t('Writing your campaign text…'));setError('');setNotice('');
    try{
      const result=await call('/v1/merchant/promotions/ai-draft',token,{
        program_id:programId,skill_id:skillId,skill_version:1,goal:goal.trim(),audience:audience.trim(),tone,
        format:creativeFormat==='mp4'||gallery.length>=2?'video':creativeFormat==='gif'?'gif':'image',
        duration_days:Number(days),watermark_text:watermark,
        creative_instructions:creativeInstructions.trim(),language:locale,
        media_key:imageOrigin==='upload'?artworkKey||null:null,
        gallery_keys:gallery.map(a=>a.media_key)
      });
      if(imageOrigin==='upload'&&!result.source_image_used)
        throw new Error('AI copy did not use the uploaded picture. Retry after checking the image upload.');
      editStoryCopy(setHeadline,result.draft.headline);setMessage(result.draft.message);
      setDraftPreview(result.draft);
      setNotice(result.fallback_used?(locale==='ro'?'Text creat cu modelul OpenAI de rezervă. Verifică textul înainte de salvare.':'Draft created with the backup OpenAI model. Review before saving.'):result.source_image_used?'AI copy uses your uploaded picture as its subject. Review and edit before generating artwork.':'AI copy generated. Review and edit before saving; publishing remains manual.');
    }catch(e){setError(e.message)}finally{setAiBusy(false);finishAIProgress()}
  }
  async function generateGalleryPicture(){
    if(!canGenerateGalleryPicture({count:gallery.length,programId,draftPreview,headline,busy:busy||assetBusy||aiBusy||websiteBusy,artworkReady:aiReadiness?.artwork_ready}))return;
    setAssetBusy(true);beginAIProgress(t('Creating campaign artwork…'));setError('');setNotice('');
    try{
      const generated=await call('/v1/merchant/promotions/ai-artwork',token,{
        program_id:programId,headline:headline.trim(),visual_brief:draftPreview.visual_brief
      });
      if(!generated.media_key||!generated.media_url||generated.media_type!=='image/jpeg')
        throw new Error('AI did not return a saved campaign picture.');
      const items=[...gallery,generated];
      setGallery(items);setMediaUrl(items[0].media_url);setMediaType('image/jpeg');
      setArtworkKey('');setRenderedKey('');setImageOrigin('upload');setRenderedSignature('');
      setLocalMediaPreview('');setUploadPending(false);setMediaPreviewError(false);
      setNotice(t('AI picture added · {count} of 5. Review your gallery before saving.',{count:items.length}));
    }catch(e){setError(e.message||'AI image generation failed.')}
    finally{setAssetBusy(false);finishAIProgress()}
  }
  async function generateAIArtwork(){
    if(imageOrigin==='upload'){
      setError('Your uploaded picture is the campaign foundation. Use Generate branded artwork to keep that picture.');return;
    }
    if(!draftPreview || !programId || !headline.trim()){
      setError('Generate and review AI campaign copy first, then create artwork.');
      return;
    }
    setAssetBusy(true);beginAIProgress(t('Creating campaign artwork…'));setError('');setNotice('');
    try{
      const generated=await call('/v1/merchant/promotions/ai-artwork',token,{
        program_id:programId,headline:headline.trim(),
        visual_brief:draftPreview.visual_brief
      });
      // Keep the original so rendering failures do not discard paid AI output.
      setArtworkKey(generated.media_key);setRenderedKey('');setMediaUrl(generated.media_url);setMediaType(generated.media_type);
      setImageOrigin('ai');setRenderedSignature('');
      setLocalMediaPreview('');setUploadPending(false);setMediaPreviewError(false);
      try{
        const branded=await call('/v1/merchant/promotions/media/render',token,{
          media_key:generated.media_key,format:creativeFormat,
          headline:headline.trim(),watermark_text:watermark.trim()||'Pruvs Business'
        });
        setMediaUrl(branded.media_url);setMediaType(branded.media_type);setRenderedKey(branded.media_key||'');
        setRenderedSignature(renderSignature);
        setNotice(creativeFormat==='png'?
          'AI image generated and branded. Review the preview, save as draft and publish when approved.':
          t('AI created the source image and Pruvs rendered the selected {format} animation. Review it before saving.',{format:creativeFormat.toUpperCase()}));
      }catch(renderError){
        setError(t('AI image was saved, but branding failed: {error}. Use Generate branded artwork to retry.',{error:t(renderError.message)}));
      }
    }catch(e){setError(e.message||'AI image generation failed.')}
    finally{setAssetBusy(false);finishAIProgress()}
  }
  function applyGallery(items){
    setPreviewMovie(false);setCreativeFormat('gallery');setRenderedSignature('');
    if(mediaType?.startsWith('video/'))setNotice(t('Photos changed. Create the story again to include the new selection.'));
    setGallery(items);setMediaUrl(items[0]?.media_url||'');setMediaType('image/jpeg');
    setArtworkKey('');setRenderedKey('');setImageOrigin(items.length?'upload':'');setMediaPreviewError(false);
    setLocalMediaPreview('');setUploadPending(false);setDraftPreview(null);
  }
  function detachAsset(asset){
    setError('');
    if(!gallery.length){removeMedia();setDraftPreview(null);return}
    const photos=gallery.filter(item=>item.media_url!==asset.media_url);
    applyGallery(photos);
    if(photos.length===gallery.length){
      setDraftPreview(draftPreview);
      setNotice(locale==='ro'?'Filmul a fost eliminat. Fotografiile au fost păstrate.':'Movie removed. Your photos are still in the draft.');
    }
  }
  async function uploadGallery(files){
    if(assetBusy||aiBusy)return;
    const selected=Array.from(files);
    if(!selected.length)return;
    if(gallery.length+selected.length>5){setError('Campaign galleries allow five photos. Select fewer photos or remove a gallery photo first.');return;}
    if(selected.some(file=>!['image/jpeg','image/png','image/webp'].includes(file.type)||!file.size||file.size>6000000)){
      setError('Each picture must be JPEG, PNG or WebP and under 6 MB. No pictures were uploaded.');return;
    }
    setAssetBusy(true);setError('');let next=[...gallery];
    try{
      for(const file of selected){
        const form=new FormData();form.append('file',file);
        const resp=await fetch(API+'/v1/merchant/promotions/media/upload',{method:'POST',headers:{Authorization:'Bearer '+token},body:form});
        const data=await resp.json().catch(()=>({}));
        if(!resp.ok||!data.media_key||!data.media_url)throw Error(typeof data.detail==='string'?data.detail:'Picture upload failed. Retry the remaining pictures.');
        next.push(data);applyGallery([...next]);
      }
      setNotice('Pictures uploaded. Choose the cover and order before saving.');
    }catch(e){setError(e.message)}finally{setAssetBusy(false)}
  }
  async function findWebsiteImages(event){
    event?.preventDefault();setWebsiteBusy(true);setError('');setWebsiteCandidates([]);setSelectedWebsiteImages([]);
    try{const result=await call('/v1/merchant/promotions/media/website-candidates',token,{website_url:websiteUrl.trim()});setWebsiteUrl(result.website_url||websiteUrl.trim());setWebsiteCandidates(result.candidates||[]);setNotice(result.candidates?.length?'Select the photos you want to add, then import them together. Confirm that your business has permission to use them.':'No public campaign images were found on that website.');}
    catch(e){setError(e.message)}finally{setWebsiteBusy(false)}
  }
  function toggleWebsiteImage(url){
    setError('');
    if(selectedWebsiteImages.includes(url)){
      setSelectedWebsiteImages(selectedWebsiteImages.filter(item=>item!==url));
      return;
    }
    if(selectedWebsiteImages.length>=5-gallery.length){
      setError('Campaign galleries allow five photos. Remove a gallery photo before selecting another.');
      return;
    }
    setSelectedWebsiteImages([...selectedWebsiteImages,url]);
  }
  async function importWebsiteImage(candidate){
    if(!candidate)return;
    setWebsiteBusy(true);setError('');
    try{const asset=await call('/v1/merchant/promotions/media/import-website-image',token,{website_url:websiteUrl,image_url:candidate.url});
      if(creativeFormat==='gallery'){if(gallery.length>=5)throw Error('Maximum five campaign pictures.');applyGallery([...gallery,asset]);}
      else{setGallery([]);setArtworkKey(asset.media_key);setRenderedKey('');setMediaUrl(asset.media_url);setMediaType(asset.media_type);setImageOrigin('upload');setRenderedSignature('');setDraftPreview(null);}
      setSelectedWebsiteImages(selected=>selected.filter(url=>url!==candidate.url));setNotice('Website photo imported. You can select and import more photos from these results. Review the image and your usage rights before publishing.');
    }catch(e){setError(e.message)}finally{setWebsiteBusy(false)}
  }
  async function importSelectedWebsiteImages(){
    if(creativeFormat!=='gallery'){setError('Choose Multi-picture gallery before importing multiple website photos.');return;}
    const selected=websiteCandidates.filter(candidate=>selectedWebsiteImages.includes(candidate.url));
    const capacity=5-gallery.length;
    if(!selected.length)return;
    if(selected.length>capacity){setError(`Select no more than ${capacity} additional photo${capacity===1?'':'s'}; campaign galleries allow five.`);return;}
    setWebsiteBusy(true);setError('');
    try{
      let items=[...gallery];
      const result=await importGalleryPhotos(selected,candidate=>call('/v1/merchant/promotions/media/import-website-image',token,{website_url:websiteUrl,image_url:candidate.url}),(asset,candidate)=>{
        items=[...items,asset];applyGallery(items);
        setSelectedWebsiteImages(previous=>previous.filter(url=>url!==candidate.url));
        setWebsiteCandidates(previous=>previous.filter(photo=>photo.url!==candidate.url));
      });
      if(result.imported.length)setNotice(t('{count} website photos imported. Review or reorder them before saving.',{count:result.imported.length}));
      if(result.failed.length)setError(t('Some website photos could not be imported. Try another photo or upload a JPEG, PNG or WebP from your device. Your successful imports and campaign text are kept.'));
    }catch(e){setError(e.message||'Selected website photos could not be imported.');}
    finally{setWebsiteBusy(false)}
  }
  async function renderGalleryStory(){
    if(gallery.length<2||!hasValidCopy||assetBusy||aiBusy||busy)return;
    setAssetBusy(true);beginAIProgress(t('Building your short story…'));setError('');setNotice('Creating a short story with scene changes and transitions…');
    try{const result=await call('/v1/merchant/promotions/media/story',token,{gallery_keys:gallery.map(item=>item.media_key),headline:headline.trim(),message:message.trim(),cta:draftPreview?.cta||t('Visit us again'),motion_storyboard:draftPreview?.motion_storyboard||'Gentle pan left',watermark_text:watermark.trim()||'Pruvs Business',format:'mp4'});
      if(!result.media_url||!result.media_key||result.media_type!=='video/mp4')throw Error(t('The movie was not stored. Your photos are kept; try creating the story again.'));
      setMediaUrl(result.media_url);setMediaType(result.media_type);setArtworkKey('');setRenderedKey(result.media_key);setRenderedSignature(["mp4",headline.trim(),watermark.trim()].join('|'));setCreativeFormat('gallery');setImageOrigin('upload');setMediaPreviewError(false);setPreviewMovie(true);setNotice(t('Story created and added to your preview. Save the draft to keep it.'));
    }catch(e){setError(t('Could not create the short story. {detail}',{detail:t(!e.status||e.status>=500?'Your photos and text are still here. Retry shortly or save the photo gallery without a movie.':e.message||'Try again.')}));setNotice('');}finally{setAssetBusy(false);finishAIProgress()}
  }
  function moveGallery(i,j){
    if(j<0||j>=gallery.length)return;
    const next=[...gallery];[next[i],next[j]]=[next[j],next[i]];applyGallery(next);
  }
  async function uploadArtwork(file){
    if(!file)return;
    if(!['image/jpeg','image/png','image/webp'].includes(file.type)){
      setError('Choose a JPEG, PNG or WebP picture.');return;
    }
    if(!file.size||file.size>6000000){
      setError('Campaign pictures must be smaller than 6 MB.');return;
    }
    const localUrl=URL.createObjectURL(file);
    setLocalMediaPreview(localUrl);setUploadPending(true);setMediaPreviewError(false);
    setArtworkKey('');setRenderedKey('');setMediaUrl('');setMediaType('image/jpeg');
    setImageOrigin('');setRenderedSignature('');setDraftPreview(null);
    setAssetBusy(true);setError('');setNotice('Uploading picture to campaign storage…');
    try{
      const form=new FormData();form.append('file',file);
      const resp=await fetch(API+'/v1/merchant/promotions/media/upload',{
        method:'POST',headers:{Authorization:'Bearer '+token},body:form
      });
      const data=await resp.json().catch(()=>({}));
      if(!resp.ok){
        const detail=typeof data.detail==='string'?data.detail:'Campaign image upload failed';
        throw new Error(resp.status===503?t('{detail} (HTTP 503). Ask the administrator to check campaign R2 storage.',{detail:t(detail)}):detail);
      }
      if(!data.media_key||!data.media_url||!data.media_type)throw Error('Upload did not return a saved campaign picture.');
      setArtworkKey(data.media_key);setRenderedKey('');setMediaUrl(data.media_url);setMediaType(data.media_type);
      setImageOrigin('upload');setRenderedSignature('');
      setUploadPending(false);setMediaPreviewError(false);
      setNotice('Picture uploaded. AI will use the visible product or scene as the campaign subject; GIF/MP4 will animate this same image.');
    }catch(e){
      setUploadPending(true);
      setError(t('{detail} Local preview only: this picture is not saved and cannot be published.',{detail:t(e.message||'Picture upload failed')}));
    }finally{setAssetBusy(false)}
  }
  function renderSelectedArtwork(key){
    return call('/v1/merchant/promotions/media/render',token,{
      media_key:key,format:creativeFormat,
      headline:headline.trim()||'Pruvs Rewards',
      watermark_text:watermark.trim()||'Pruvs Business'
    });
  }
  async function renderArtwork(){
    if(!artworkKey){setError('Upload or generate a campaign picture first.');return;}
    setAssetBusy(true);beginAIProgress(t('Preparing your campaign creative…'));setError('');
    try{
      const result=await renderSelectedArtwork(artworkKey);
      setMediaUrl(result.media_url);setMediaType(result.media_type);setRenderedKey(result.media_key||'');
      setRenderedSignature(renderSignature);
      setUploadPending(false);setMediaPreviewError(false);
      setNotice(t('Branded {format} ready. Review the preview and save your promotion draft.',{format:creativeFormat.toUpperCase()}));
    }catch(e){setError(e.message)}finally{setAssetBusy(false);finishAIProgress()}
  }
  useEffect(()=>{if(!published.some(p=>p.id===programId))setProgramId(published[0]?.id||'');},[programs,programId]);
  // A changed program updates the starting brief; merchant edits remain intact otherwise.
  useEffect(()=>{
    const program=programs.find(p=>p.id===programId);
    const next=program?predefinedCampaignBrief(program,locale):'';
    setCreativeInstructions(previous=>
      (!previous||previous===lastDefaultBrief.current||
        lastBriefProgram.current!==programId)?next:previous);
    lastDefaultBrief.current=next;
    lastBriefProgram.current=programId;
  },[programId,locale]);
  useEffect(()=>{
    if(mode!=='promotions')return;
    let mounted=true;
    call('/v1/merchant/promotions/ai-readiness',token)
      .then(data=>{if(mounted)setAiReadiness(data)})
      .catch(()=>{if(mounted)setAiReadiness({copy_ready:false,artwork_ready:false,media_ready:false})});
    return()=>{mounted=false};
  },[token,mode]);
  function changeProgram(next){
    setLogo(null);setEditingPromotionId('');setProgramId(next);setHeadline('');setMessage('');setDraftPreview(null);
    resetMedia();setNotice('');setError('');
  }
  async function refresh(){
    if(mode!=='promotions')return;
    const version=++refreshVersion.current;
    const [library,allowance,profile]=await Promise.allSettled(
      ['','/quota','/ai-profile'].map(path=>call('/v1/merchant/promotions'+path,token)));
    if(version!==refreshVersion.current)return;
    if(library.status==='fulfilled')setList(library.value);
    else setError(library.reason.message);
    setQuota(allowance.value??null);setAiProfile(profile.value??null);
    if(library.status==='fulfilled'&&(allowance.status==='rejected'||profile.status==='rejected'))
      setError(t('Some campaign settings could not load. Refresh to check your limits and AI settings.'));
  }
  function startNewCampaign(){
    setLogo(null);setEditingPromotionId('');setHeadline('');setMessage('');setDays(14);setDraftPreview(null);
    resetMedia();setError('');setNotice('Create a campaign draft. Publication always requires approval.');
    setWorkspaceView('studio');setStudioStep(1);
  }
  function manage(action,p,confirmation,noticeMessage,after){
    if(confirmation&&!window.confirm(confirmation))return;
    submit(async()=>{
      const result=await call('/v1/merchant/promotions/'+p.id+'/'+action,token,{});
      if(after)after(result);
      setNotice(noticeMessage);
      await refresh();
    });
  }
  function reopenForEditing(p){
    manage('reopen',p,null,'Campaign reopened as a private editable draft.',result=>editPromotion(result));
  }
  function activeCampaignAtLocation(p){
    const targetProgram=programs.find(item=>item.id===p.program_id);
    if(!targetProgram)return null;
    return list.find(item=>{
      if(item.id===p.id||item.is_live!==true||Date.parse(item.expires_at)<=Date.now())return false;
      const liveProgram=programs.find(program=>program.id===item.program_id);
      return liveProgram?.store_id===targetProgram.store_id;
    })||null;
  }
  function blockForLocationCampaign(p,active){
    if(!active)return false;
    const targetProgram=programs.find(item=>item.id===p.program_id);
    const location=stores.find(item=>item.id===targetProgram?.store_id)?.name||p.store_name||t('this location');
    setWorkspaceView('library');
    setNotice('');
    setError(t('A live campaign already exists at "{location}" ("{headline}"). Pause it from the Live campaigns view before publishing another here. Campaigns at other locations can remain live.',{location,headline:active.headline||t('Current campaign')}));
    return true;
  }
  function confirmPublish(p){
    if(blockForLocationCampaign(p,activeCampaignAtLocation(p)))return;
    manage('publish',p,t('Publish "{headline}" to Pruvs Core? Customers will be able to discover it.',{headline:p.headline}),'Campaign published to Pruvs Core.');
  }
  function unpublishCampaign(p){
    manage('unpublish',p,t('Remove "{headline}" from customer discovery? The campaign will be paused.',{headline:p.headline}),'Campaign paused and removed from customer discovery.');
  }
  function republishCampaign(p){
    if(blockForLocationCampaign(p,activeCampaignAtLocation(p)))return;
    manage('republish',p,t('Republish "{headline}" to Pruvs Core for {days} days? This will start a new display period.',{headline:p.headline,days:p.duration_days}),
      'Campaign republished. Customer discovery uses the new publication period.');
  }
  function archiveCampaign(p){
    manage('archive',p,t('Archive "{headline}"? It will remain private and can be restored later.',{headline:p.headline}),'Campaign archived and hidden from customers.');
  }
  function restoreCampaign(p){
    manage('restore',p,null,'Archived campaign restored as a private draft.');
  }
  function deleteCampaign(p){
    if(!window.confirm(t('Permanently delete archived campaign "{headline}"? Customer loyalty history is retained. Media files are cleaned up later.',{headline:p.headline})))return;
    submit(async()=>{
      await call('/v1/merchant/promotions/'+p.id,token,{},'DELETE');
      setNotice('Campaign permanently deleted. Customer loyalty history is retained.');
      await refresh();
    });
  }
  useEffect(()=>{refresh();},[token,mode]);
  async function submit(fn){
    setBusy(true);setError('');setNotice('');
    try{await fn()}
    catch(e){
      setError(e.message||'Operation failed');
      if(e.code==='CAMPAIGN_MONTHLY_LIMIT_REACHED'){
        setError(t('Monthly campaign widget limit reached.'));
        const reset=e.payload?.resets_at?new Date(e.payload.resets_at).toLocaleDateString(locale==='ro'?'ro-RO':'en-GB'):'';
        setNotice(t('You have used all {limit} campaign widgets this month. Top up your campaign allowance or try again after {date}.',{limit:e.payload?.limit||3,date:reset}));
      }
      if(onOpenLoyalty&&e.code==='RECEIPT_ACTIVATION_INCOMPLETE'){
        onOpenLoyalty();
      }else if(onOpenLoyalty&&e.status===409){
        try{
          const readiness=await call('/v1/merchant/receipt-pilot/readiness',token);
          if(readiness?.receipt_review_ready===false){
            setError('Receipt reward activation is incomplete. Opening the Loyalty checklist.');
            onOpenLoyalty();
          }
        }catch{}
      }
    }finally{setBusy(false)}
  }
  return <section id="pruvs-business-campaign-workspace" className="panel promo-console">
    <div className="panel-heading"><h2>{t(mode==='promotions'?'Campaigns':'Issue purchase verification code')}</h2>{mode!=='promotions'&&<span>PRUVS PILOT</span>}</div>
    {error&&!(mode==='promotions'&&workspaceView==='studio')&&<InlineError className="promo-error" message={error} onDismiss={()=>setError('')}/>}
    {notice&&!(mode==='promotions'&&workspaceView==='studio')&&<p className="promo-notice" role="status"><CheckCircle2 size={16}/>{t(notice)}</p>}
    {mode==='promotions'?<>
      <div className="pruvs-campaign-workspace-tabs" role="group" aria-label={t('Campaign workspace views')}>
        <button type="button" className={workspaceView==='studio'?'active':''} aria-pressed={workspaceView==='studio'} onClick={()=>setWorkspaceView('studio')}><Sparkles size={17}/> {t('Campaign Studio')}</button>
        <button type="button" className={workspaceView==='library'?'active':''} aria-pressed={workspaceView==='library'} onClick={()=>setWorkspaceView('library')}><Megaphone size={17}/> {t('Campaign Library')} <span>{t('{count} unpublished',{count:list.filter(p=>p.status==='draft'||p.status==='paused').length})}</span></button>
      </div>
      {workspaceView==='studio'&&canManage&&<>
      <section className="pruvs-ai-studio">
        {error&&<InlineError className="promo-error" message={error} onDismiss={()=>setError('')}/>}
        {notice&&<p className="promo-notice" role="status"><CheckCircle2 size={16}/>{t(notice)}</p>}
        <div className="pruvs-ai-studio-heading">
          <span className="pruvs-studio-2027-icon"><Sparkles size={23}/></span>
          <div className="pruvs-studio-2027-heading-copy">
            <h3>{t('Create a campaign')}</h3>
            <p>{t('Use your photo, refine the message and preview the offer before publishing.')}</p>
          </div>
          <span className="pruvs-studio-2027-privacy"><CheckCircle2 size={15}/> {t('Approval required before publishing')}</span>
        </div>
        {quota&&<div className="pruvs-campaign-quota" role="status">
          <div><b>{t('Campaign allowance')}</b><span>{t('{used} of {limit} campaign widgets used this month',{used:quota.created,limit:quota.monthly_limit})}</span></div>
          <div className="pruvs-campaign-quota-track" aria-label={t('{used} of {limit} used',{used:quota.created,limit:quota.monthly_limit})}><i style={{width:`${Math.min(100,quota.created/quota.monthly_limit*100)}%`}}/></div>
          <small>{t('One live campaign per location. Other locations can have live campaigns at the same time. · Resets {date}',{date:new Date(quota.resets_at).toLocaleDateString(locale==='ro'?'ro-RO':'en-GB')})}</small>
          {aiProfile&&<small>{t(aiProfile.customized?'Your campaign AI script is personalized. Your saved copy edits guide future drafts.':'Your saved campaign copy edits guide future AI drafts.')}</small>}
        </div>}
        <div className="pruvs-studio-2027-progress" aria-label={t('Campaign creation steps')}>
          {[
            {number:1,title:t('Campaign details'),summary:t('Offer and audience')},
            {number:2,title:t('Photos'),summary:t(gallery.length?'{count} of 5 added':'Optional',{count:gallery.length})},
            {number:3,title:t('AI copy'),summary:t(hasValidCopy?'Ready to review':'Generate and edit')},
            {number:4,title:t('Test and save'),summary:t('Preview before saving')},
          ].map(step=><button type="button" key={step.number} className={`${studioStep===step.number?'is-current ':''}${studioStep>step.number?'is-done':''}`} disabled={step.number>studioStep||aiBusy||assetBusy||logoBusy} aria-current={studioStep===step.number?'step':undefined} onClick={()=>{setStudioStep(step.number);setError('');}}><span>0{step.number}</span><b>{step.title}</b><small>{step.summary}</small></button>)}
        </div>
        {aiProgress&&<div className="pruvs-ai-progress" role="status" aria-live="polite">
          <div className="pruvs-ai-progress-copy"><b>{aiProgress.label}</b><span>{aiProgress.percent}%</span></div>
          <progress max="100" value={aiProgress.percent} aria-label={t('Estimated AI progress: {percent} percent',{percent:aiProgress.percent})}/>
          <small>{t('Estimated progress; generation time varies. Keep this page open while Pruvs AI works.')}</small>
        </div>}
        <div className={`pruvs-studio-2027-workspace ${studioStep===4?'is-review':''}`}>
          <div className="pruvs-studio-2027-editor">
        {studioStep===1&&<>
        <label className="pruvs-ai-program-select">{t('Published loyalty program')}<select required value={programId} disabled={Boolean(editingPromotionId)} onChange={e=>changeProgram(e.target.value)}>{published.map(p=><option key={p.id} value={p.id}>{programDisplayName(p)}</option>)}</select></label>
        <div className="pruvs-ai-grid">
          <label>{t('Campaign specialist')}<select value={skillId} onChange={e=>{const id=e.target.value;setSkillId(id);const skill=skills.find(s=>s.id===id);if(skill)setCreativeInstructions(locale==='ro'?skill.briefRo:skill.briefEn);}}>{skills.map(s=><option key={s.id} value={s.id}>{locale==='ro'?s.ro:s.en}</option>)}</select></label>
          <label>{t('Campaign goal')}<input value={goal} minLength={8} maxLength={300} onChange={e=>setGoal(e.target.value)}/></label>
          <label>{t('Target audience')}<input value={audience} maxLength={140} onChange={e=>setAudience(e.target.value)}/></label>
          <label>{t('Brand tone')}<select value={tone} onChange={e=>setTone(e.target.value)}><option value="friendly">{t('Friendly')}</option><option value="premium">{t('Premium')}</option><option value="playful">{t('Playful')}</option><option value="professional">{t('Professional')}</option></select></label>
          <label>{t('Creative format')}<select value={creativeFormat} onChange={e=>{if(e.target.value!==creativeFormat){if((e.target.value==='gallery')!==(creativeFormat==='gallery')){if((gallery.length||mediaUrl)&&!window.confirm(t('Changing gallery mode removes the selected artwork. Continue?')))return;resetMedia();}setSelectedWebsiteImages([]);setCreativeFormat(e.target.value);}}}><option value="gallery">{t('Multi-picture gallery')}</option><option value="png">{t('Branded image')}</option><option value="gif">{t('Animated GIF (3 seconds)')}</option><option value="mp4">{t('Short video MP4 (3 seconds)')}</option></select></label>
          <label>{t('Watermark text')}<input value={watermark} maxLength={70} onChange={e=>editStoryCopy(setWatermark,e.target.value)}/></label>
        </div>
        <div className="pruvs-merchant-logo-editor">
          <strong>{t('Merchant logo')}</strong>
          <p className="helper">{t('Upload your official logo. It stays separate from the AI artwork and appears on the customer widget.')}</p>
          {logo?.media_url&&<img src={logo.media_url} alt={t('Merchant logo')} style={{width:64,height:64,objectFit:'contain',background:'#fff',borderRadius:10}}/>}
          <label className="btn outline">{t(logoBusy?'Uploading logo…':logo?'Replace logo':'Upload logo')}<input type="file" accept="image/png,image/jpeg,image/webp" disabled={logoBusy||busy} onChange={e=>{const file=e.target.files?.[0];e.target.value='';uploadLogo(file)}}/></label>
          {logo&&<button type="button" className="btn subtle" disabled={logoBusy||busy} onClick={()=>setLogo(null)}>{t('Remove logo')}</button>}
        </div>
        {currentProgram&&<div className="pruvs-ai-criteria"><strong>{t('Program conditions (locked)')}</strong><small>{programDisplayName(currentProgram)} · {t('Minimum {minimum} RON · {count} verified purchases → {reward} RON reward',{minimum:(currentProgram.min_purchase_minor/100).toFixed(2),count:currentProgram.stamps_required,reward:(currentProgram.reward_minor/100).toFixed(2)})}</small></div>}
        </>}
        {studioStep===2&&<div className="pruvs-ai-image-source" aria-label={t('Main campaign picture and subject')}>
          <div><h4>1. {t('Main campaign picture and subject')}</h4>
            <p>{t('Upload a product or scene photo first. Pruvs AI will describe what is visible in this image and use it as the main subject. PNG, GIF and MP4 will use the same photo.')}</p></div>
          <label className="btn outline pruvs-ai-file"><ImagePlus size={17}/>{creativeFormat==='gallery'?t('Add campaign pictures · {count} of 5',{count:gallery.length}):t(imageOrigin==='upload'?'Replace main picture':'Upload main campaign picture')}
            <input type="file" multiple={creativeFormat==='gallery'} accept="image/jpeg,image/png,image/webp" disabled={assetBusy||aiBusy||(creativeFormat==='gallery'&&gallery.length>=5)} onChange={e=>{const files=Array.from(e.target.files||[]);e.target.value='';if(creativeFormat==='gallery')uploadGallery(files);else uploadArtwork(files[0])}}/></label>
          {creativeFormat==='gallery'&&<div className="pruvs-ai-grid">{gallery.map((a,i)=><div key={a.media_key} className="panel"><img src={a.media_url} alt={t('Campaign picture')+' '+(i+1)} style={{width:'100%',maxHeight:120,objectFit:'cover'}}/><small>{i===0?t('Cover photo'):t('Picture')+' '+(i+1)}</small><div className="pruvs-ai-actions"><button type="button" className="btn outline" aria-label={t('Move picture left')} disabled={assetBusy||i===0} onClick={()=>moveGallery(i,i-1)}>←</button><button type="button" className="btn outline" aria-label={t('Move picture right')} disabled={assetBusy||i===gallery.length-1} onClick={()=>moveGallery(i,i+1)}>→</button><button type="button" className="btn outline" disabled={assetBusy} onClick={()=>applyGallery(gallery.filter((_,j)=>i!==j))}>{t('Remove')}</button></div></div>)}</div>}
          <form className="pruvs-website-image-import" onSubmit={findWebsiteImages}>
            <label>{t('Restaurant website') }<input type="url" value={websiteUrl} maxLength={500} placeholder="https://restaurant.example" onChange={e=>setWebsiteUrl(e.target.value)}/></label>
            <button type="submit" className="btn outline" disabled={websiteBusy||assetBusy||websiteUrl.trim().length<8}>{t(websiteBusy?'Searching website…':'Find website photos')}</button>
            <small>{t('Pruvs only checks public HTTPS pages and images. Import only photos you have permission to use.')}</small>
          </form>
          {websiteCandidates.length>0&&<>
            {creativeFormat!=='gallery'&&<p className="helper">{t('To select and import multiple photos, choose Multi-picture gallery above.')}</p>}
            <div className="pruvs-ai-grid" aria-label={t('Restaurant website photo options')}>
              {websiteCandidates.map((candidate,index)=><article className="panel" key={candidate.url}>
                <img src={candidate.url} alt={t('Website photo option')+' '+(index+1)} style={{width:'100%',maxHeight:140,objectFit:'cover'}} loading="lazy"/>
                <small>{candidate.host}</small>
                <label className="pruvs-website-image-choice">
                  <input type={creativeFormat==='gallery'?'checkbox':'radio'} name={creativeFormat==='gallery'?undefined:'website-photo'} checked={selectedWebsiteImages.includes(candidate.url)} disabled={websiteBusy||assetBusy||(creativeFormat==='gallery'&&!selectedWebsiteImages.includes(candidate.url)&&gallery.length+selectedWebsiteImages.length>=5)} onChange={()=>creativeFormat==='gallery'?toggleWebsiteImage(candidate.url):setSelectedWebsiteImages([candidate.url])}/>
                  {t('Select photo')}
                </label>
              </article>)}
            </div>
            <div className="pruvs-website-import-actions">
              <small aria-live="polite">{creativeFormat==='gallery'?t('{selected} selected · {remaining} gallery spaces left',{selected:selectedWebsiteImages.length,remaining:Math.max(0,5-gallery.length)}):t('{count} photo selected',{count:Math.min(1,selectedWebsiteImages.length)})}</small>
              <button type="button" className="btn primary" disabled={websiteBusy||assetBusy||aiBusy||!selectedWebsiteImages.length||(creativeFormat==='gallery'&&selectedWebsiteImages.length>5-gallery.length)} onClick={()=>creativeFormat==='gallery'?importSelectedWebsiteImages():importWebsiteImage(websiteCandidates.find(candidate=>candidate.url===selectedWebsiteImages[0]))}>
                {t(websiteBusy?'Adding photos…':creativeFormat==='gallery'?'Import selected photos ({count})':'Import selected photo',{count:selectedWebsiteImages.length})}
              </button>
            </div>
          </>}
                     {imageOrigin==='upload'&&<small role="status">{t(creativeFormat==='gallery'?'The first picture is the cover. AI uses all selected pictures.':'The uploaded picture is the main visual for this campaign.')}</small>}
          {!mediaUrl&&!localMediaPreview&&<small>{t('Optional for a text-only promotion. To make a photo-led campaign, upload the image before generating copy.')}</small>}
        </div>}
        {studioStep===1&&<>
        <div className="pruvs-ai-brief-editor" aria-label={t('Predefined campaign brief editor')}>
          <div className="row between wrap"><h4>2. {t('Predefined campaign text · edit before generating')}</h4>
            <button type="button" className="btn subtle" disabled={!currentProgram||aiBusy||assetBusy} onClick={()=>setCreativeInstructions(predefinedCampaignBrief({...currentProgram,title:programDisplayName(currentProgram)},locale))}>{t('Restore predefined text')}</button></div>
          <label htmlFor="pruvs-campaign-brief">{t('Your campaign instructions')}</label>
          <textarea id="pruvs-campaign-brief" value={creativeInstructions} rows={6} maxLength={1200}
            placeholder={t('Describe the promotion you want Pruvs AI to write.')}
            onChange={e=>setCreativeInstructions(e.target.value)}/>
          <small>{creativeInstructions.length}/1200 {t('characters · This editable brief guides AI copy generation. The locked loyalty conditions above always take priority.')}</small>
        </div>
        {aiReadiness&&<div className="helper" role="status">
          {t('AI copy: {copy} · AI artwork: {artwork} · Campaign media storage: {media}.',{
            copy:t(aiReadiness.copy_ready?'Configured':'Unavailable'),
            artwork:t(aiReadiness.artwork_ready?'Configured':'Unavailable'),
            media:t(aiReadiness.media_ready?'Configured':'Needs attention'),
          })}
          {aiReadiness.media_ready===false&&<InlineError className="promo-error" message={
            aiReadiness.media_issue==='missing_settings'?t('Missing Render settings: {settings}',{settings:(aiReadiness.media_missing_settings||[]).join(', ')}):
             t(aiReadiness.media_issue==='invalid_r2_endpoint'?'The R2 endpoint must be an HTTPS S3 API URL (not the public r2.dev URL).':
              aiReadiness.media_issue==='invalid_public_base_url'?'The public base URL must start with https:// and contain only the media base path.':
              aiReadiness.media_issue==='public_hostname_not_allowlisted'?'The public base URL hostname is not present in PRUVS_CAMPAIGN_MEDIA_HOSTS. Use the hostname only, without https://.':
              'Check campaign storage URLs in the Render service environment.')
          }/>}
          {aiReadiness.media_ready===true&&!aiReadiness.ai_images_enabled&&<p>{t('AI image generation is disabled by PRUVS_BUSINESS_AI_IMAGES_ENABLED.')}</p>}
          <small>{t('Configuration checks do not validate R2 write permissions. Generation may incur provider charges. Nothing publishes automatically.')}</small>
        </div>}
        </>}
        {studioStep===3&&<>
        <div className="pruvs-ai-copy-editor" aria-label={t('Review campaign copy before artwork')}>
          <h4>3. {t('Campaign copy · review and edit before generating artwork')}</h4>
          <p className="helper">{t('Generate AI copy from your edited brief, then review the resulting headline and message before making artwork.')} {t('Keep numerical reward conditions in the loyalty program, not the campaign headline or message.')}</p>
          <label>{t('Promotion headline')}<input disabled={aiBusy} value={headline} minLength={5} maxLength={100} required placeholder={t('A little extra for your next visit')} onChange={e=>editStoryCopy(setHeadline,e.target.value)}/><small className="pruvs-studio-char-count">{headline.length}/100 {t('characters · Visible on the Core preview')}</small></label>
          <label>{t('Promotional message')}<textarea disabled={aiBusy} value={message} minLength={10} maxLength={500} required rows={4} placeholder={t('Join our loyalty program and earn a reward after qualifying visits.')} onChange={e=>editStoryCopy(setMessage,e.target.value)}/><small className="pruvs-studio-char-count">{message.length}/500 {t('characters · Core cards show a concise version')}</small></label>
        </div>
        <div className="pruvs-ai-actions"><button type="button" className="btn primary" disabled={!programId||uploadPending||mediaPreviewError||aiBusy||assetBusy||busy||aiReadiness?.copy_ready===false} onClick={generateDraft}><WandSparkles size={17}/>{t(aiBusy?'Creating AI draft…':'Generate AI copy')}</button></div>
        </>}
        {studioStep===4&&<>
        {creativeFormat==='gallery'?<div className="pruvs-ai-actions"><button type="button" className="btn primary" disabled={!canGenerateGalleryPicture({count:gallery.length,programId,draftPreview,headline,busy:busy||assetBusy||aiBusy||websiteBusy,artworkReady:aiReadiness?.artwork_ready})} onClick={generateGalleryPicture}><Sparkles size={17}/>{t(assetBusy?'Creating artwork…':'Generate AI gallery picture · {count} of 5',{count:gallery.length})}</button><button type="button" className="btn outline" disabled={assetBusy||aiBusy||websiteBusy} onClick={()=>{setStudioStep(2);setError('');}}><ImagePlus size={17}/>{t('Add or manage photos')}</button><p className="helper">{t(gallery.length>=5?'Gallery is full. Remove a picture to add another.':!draftPreview?'Generate AI copy in step 3 before creating artwork.':aiReadiness?.artwork_ready===false?'AI artwork is unavailable. Upload photos or save the campaign without pictures.':'Generate one AI picture at a time, or use your own photos. You can also save without pictures.')}</p></div>:<div className="pruvs-ai-actions">{imageOrigin==='upload'?<p className="pruvs-ai-photo-note" role="status">{t('Your uploaded picture will be used in the campaign creative.')}</p>:<button type="button" className="btn primary" disabled={creativeFormat==='gallery'||!programId||!draftPreview||!headline.trim()||assetBusy||aiBusy||busy||aiReadiness?.artwork_ready===false} onClick={generateAIArtwork}><Sparkles size={17}/>{t(assetBusy?'Creating artwork…':creativeFormat==='png'?'Generate AI image (no photo)':'Generate AI source + {format}',{format:creativeFormat.toUpperCase()})}</button>}
          <button type="button" className="btn outline" disabled={creativeFormat==='gallery'||!artworkKey||assetBusy||!headline.trim()} onClick={renderArtwork}><Film size={17}/>{assetBusy?t('Processing artwork…'):t('Generate {format} artwork',{format:creativeFormat.toUpperCase()})}</button>
        </div>}
        {draftPreview&&<div className="pruvs-ai-preview"><strong>{t('AI copy preview')}</strong><p><b>{draftPreview.cta}</b> · {draftPreview.visual_brief}</p>{draftPreview.motion_storyboard&&<small>{t('Suggested motion: {motion}',{motion:draftPreview.motion_storyboard})}</small>}</div>}
        <p className="helper">{t(creativeFormat==='gallery'?'Gallery photos appear in the customer carousel. Add up to five pictures.':creativeFormat==='png'?'The selected output is a still image. Choose GIF or MP4 to create a short moving campaign.':'AI creates the source picture; Pruvs then turns it into the selected three-second {format} with subtle motion.',{format:creativeFormat.toUpperCase()})}</p>
        {mediaNeedsRendering&&<p className="helper" role="status">{t('Saving this promotion will generate the {format} creative automatically.',{format:creativeFormat.toUpperCase()})}</p>}
        {mediaUrl&&!artworkKey&&mediaType!==targetMediaType&&<p className="helper">{t("To change this saved campaign's format, upload its original picture again.")}</p>}
        <p className="helper">{t('Review and approve the message and selected format before publishing.')}</p>
        </>}
        </div>
        {studioStep===4&&<div className="pruvs-studio-2027-preview" id="pruvs-campaign-preview" ref={previewRef} tabIndex={-1}>
            <CorePromotionPreview
              key={previewRevision} storeName={currentProgram?programLocationName(currentProgram):''} storeAddress={stores.find(s=>s.id===currentProgram?.store_id)?.address}
              onRemove={detachAsset} onRemoveLogo={()=>setLogo(null)} locked={busy||assetBusy||logoBusy||aiBusy||websiteBusy||uploadPending}
              program={currentProgram} merchantName={merchantName} merchantLogo={logo?.media_url}
              headline={headline} message={message}
              mediaUrl={displayedMediaUrl} mediaType={mediaType} gallery={gallery} showMovie={previewMovie}
              mediaPending={uploadPending}
              onMediaError={()=>{if(mediaUrl&&!uploadPending&&displayedMediaUrl===mediaUrl)setMediaPreviewError(true)}}

            />
            {(mediaUrl||localMediaPreview)&&<div className="pruvs-studio-2027-media-actions">
              <p role="status">{uploadPending?t('Local preview only — upload pending or unsuccessful. Saving is blocked.'):mediaPreviewError?t('Stored picture could not be loaded. Fix the media URL before saving.'):t('Creative stored · {type}',{type:mediaType})}</p>
              <div className="pruvs-studio-2027-media-row">
                {mediaUrl&&mediaType?.startsWith('video/')&&<><button type="button" className="btn outline" onClick={()=>{setPreviewMovie(true);reloadPreview(n=>n+1)}}>{t('Play story')}</button><a className="btn outline" href={mediaUrl} target="_blank" rel="noopener noreferrer">{t('Open movie')}</a><small>{t('Story added · {count} photos + movie',{count:gallery.length})}</small></>}
                {mediaPreviewError&&<button type="button" className="btn subtle" onClick={()=>{setMediaPreviewError(false);reloadPreview(n=>n+1)}}>{t('Retry preview')}</button>}
                {(!gallery.length&&uploadPending)&&<button type="button" className="btn outline" disabled={assetBusy} onClick={removeMedia}>{t('Remove photo')}</button>}
              </div>
            </div>}
            <p className="pruvs-studio-2027-preview-note">{t('This card uses the same campaign styles as Pruvs Core. Previewing does not publish an offer or award a stamp.')}</p>
          </div>}
        </div>
      </section>
      {studioStep===4&&<form className="promo-form" onSubmit={e=>{
        e.preventDefault();
        if(logoBusy||busy||aiBusy||assetBusy||websiteBusy)return;
        if(mediaCannotSave){setError('The selected picture is not stored or its public preview failed. Remove it to save text only, or upload again.');return;}
        if(!programId||!hasValidCopy||!Number.isInteger(Number(days))||Number(days)<1||Number(days)>90){
          setError('Choose a program, a headline (5–100 characters), a message (10–500 characters) and display days (1–90).');
          return;
        }
        submit(async()=>{
          let savedMediaUrl=mediaUrl;
          let savedMediaType=mediaType;
          let savedRenderedKey=renderedKey;
          if(mediaNeedsRendering){
            const rendered=await renderSelectedArtwork(artworkKey);
            if(!rendered.media_url||rendered.media_type!==targetMediaType)
              throw new Error('Artwork generation did not return the selected media format. Nothing was saved.');
            savedMediaUrl=rendered.media_url;
            savedMediaType=rendered.media_type;
            savedRenderedKey=rendered.media_key||'';
            setMediaUrl(savedMediaUrl);setMediaType(savedMediaType);
            setRenderedSignature(renderSignature);
          }
          const payload={program_id:programId,headline:headline.trim(),message:message.trim(),duration_days:Number(days),
            media_url:savedMediaUrl||null,media_type:savedMediaUrl?savedMediaType:null,media_alt:headline.trim(),
            gallery_keys:gallery.map(a=>a.media_key),
            media_key:artworkKey||null,
            rendered_media_key:savedRenderedKey||null,
            merchant_logo_key:logo?.media_key||null,
            ai_feedback:draftPreview?{generated_headline:draftPreview.headline,generated_message:draftPreview.message}:null};
          if(editingPromotionId)await call('/v1/merchant/promotions/'+editingPromotionId,token,payload,'PATCH');
          else await call('/v1/merchant/promotions',token,payload);
          setLogo(null);setEditingPromotionId('');setHeadline('');setMessage('');setDraftPreview(null);resetMedia();
          setNotice('Promotion saved as draft. Manage it in your Campaign Library when ready.');
          await refresh();setWorkspaceView('library');
        });
      }}>
        <p className="helper">{t('Review the editable campaign text above before saving. Publishing remains a separate merchant approval action.')}</p>
        <label>{t('Display period (days)')}<input type="number" min="1" max="90" value={days} onChange={e=>setDays(e.target.value)}/></label>
        <div className="pruvs-ai-actions pruvs-studio-final-actions">
          {(creativeFormat==='gallery'||gallery.length>=2)&&<button type="button" className="btn primary pruvs-story-create" disabled={assetBusy||aiBusy||busy||gallery.length<2||!hasValidCopy} onClick={renderGalleryStory}><Film size={17}/>{t(assetBusy?'Creating campaign story…':'Create short story from all {count} photos',{count:gallery.length})}</button>}
          <button type="button" className="btn outline" onClick={testCampaignPreview}><CheckCircle2 size={17}/>{t('Test campaign preview')}</button>
          <button className="btn primary" disabled={busy||assetBusy||logoBusy||!programId||mediaCannotSave}>{t(editingPromotionId?'Update promotion draft':'Save promotion draft')}</button>
          {editingPromotionId&&<button type="button" className="btn subtle" onClick={()=>{setLogo(null);setEditingPromotionId('');setHeadline('');setMessage('');resetMedia();setNotice('Draft editing canceled.')}}>{t('Cancel editing')}</button>}
        </div>
      </form>}
      <div className="pruvs-studio-step-nav">
        <button type="button" className="btn outline" disabled={studioStep===1||aiBusy||assetBusy} onClick={()=>{setError('');setStudioStep(current=>Math.max(1,current-1));}}>{t('Back')}</button>
        <span>{t('Step {step} of 4',{step:studioStep})}</span>
        {studioStep<4&&<button type="button" className="btn primary" disabled={aiBusy||assetBusy||(studioStep===3&&!hasValidCopy)} onClick={advanceStudio}>{t('Continue')}</button>}
      </div>
      {!published.length&&<p className="helper">{t('Publish a loyalty program first to create a promotion.')}</p>}
      </>}
      {workspaceView==='studio'&&!canManage&&<p className="helper">{t('Only merchant owners or managers can edit and publish campaigns. You may review the campaign library.')}</p>}
      {workspaceView==='library'&&<CampaignLibrary campaigns={list} busy={busy} canManage={canManage}
        focusCampaignId={focusCampaignId} onFocusHandled={onCampaignFocusHandled}
        onCreate={canManage?startNewCampaign:undefined}
        onEdit={canManage?p=>editPromotion(p):undefined}
        onCopy={canManage?p=>editPromotion(p,true):undefined}
        onPublish={canManage?confirmPublish:undefined}
        onUnpublish={canManage?unpublishCampaign:undefined}
        onRepublish={canManage?republishCampaign:undefined}
        onReopen={canManage?reopenForEditing:undefined}
        onArchive={canManage?archiveCampaign:undefined}
        onRestore={canManage?restoreCampaign:undefined}
        onDelete={canManage?deleteCampaign:undefined}/>}
    </>:<>
      <p className="helper">After a completed sale, issue a one-time purchase code. Give it to the customer, who must select an owned receipt in Pruvs. The claim still requires your approval before any stamps are credited. This pilot does not verify the fiscal transaction with a POS.</p>
      <form className="promo-form" onSubmit={e=>{e.preventDefault();submit(async()=>{const value=Math.round(Number(amount)*100);if(!Number.isSafeInteger(value)||value<=0)throw new Error('Enter a valid amount.');const result=await call('/v1/merchant/pilot/purchases/issue',token,{program_id:programId,amount_minor:value});setCode({...result,program_id:programId});setNotice('Code created for completed checkout. It expires after 30 minutes.')})}}>
        <label>Published loyalty program<select required value={programId} onChange={e=>changeProgram(e.target.value)}>{published.map(p=><option key={p.id} value={p.id}>{programDisplayName(p)}</option>)}</select></label>
        <label>Actual completed receipt amount (RON)<input type="number" min="0.01" step="0.01" required value={amount} onChange={e=>setAmount(e.target.value)}/></label>
        <button className="btn primary" disabled={!programId||busy}><Ticket size={17}/> Issue one-time purchase code</button>
      </form>
      {code&&<div className="promo-code"><small>ONE USE • SHARE WITH CUSTOMER AFTER PAYMENT</small><strong>{code.purchase_code}</strong><p>{(code.amount_minor/100).toFixed(2)} {code.currency} · Expires {new Date(code.expires_at).toLocaleTimeString()}</p><div className="promo-qr">
        <QRCodeSVG size={180} value={(import.meta.env.VITE_PRUVS_CUSTOMER_URL||window.location.origin).replace(/\/$/,'')+'/rewards#loyalty='+code.program_id+'.'+code.purchase_code}/>
        <p>Customer scans this QR to open Pruvs. They still select the saved receipt and agree to share it for verification.</p>
      </div>
      <button className="btn subtle" onClick={()=>navigator.clipboard?.writeText(code.purchase_code)}>Copy code</button>
      <button className="btn subtle" onClick={()=>navigator.clipboard?.writeText((import.meta.env.VITE_PRUVS_CUSTOMER_URL||window.location.origin).replace(/\/$/,'')+'/rewards#loyalty='+code.program_id+'.'+code.purchase_code)}>Copy Pruvs link</button></div>}
    </>}
  </section>;
}
