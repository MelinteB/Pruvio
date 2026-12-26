import React from 'react';
import {render,screen,fireEvent,cleanup,act} from '@testing-library/react';
import {afterEach,beforeEach,describe,it,expect,vi} from 'vitest';
import CampaignCreative,{hasCampaignCreative} from './CampaignCreative.jsx';
import CampaignGallery,{campaignMediaAssets} from './CampaignGallery.jsx';
import CorePromotionPreview from '../../business_frontend/src/CorePromotionPreview.jsx';
import PromotionConsole from '../../business_frontend/src/PromotionConsole.jsx';

const photos=Array.from({length:5},(_,i)=>({media_key:`photo-${i}`,media_url:`https://media.example.test/${i}.jpg`,media_type:'image/jpeg',media_alt:`Photo ${i}`}));
const movie={media_url:'https://media.example.test/story.mp4',media_type:'video/mp4',media_alt:'Campaign movie'};
const promotion={id:'promo',program_id:'program',status:'draft',headline:'Coffee moments',message:'Return for another delicious visit.',merchant_name:'Cafe',...movie,gallery:photos,media_assets:[{asset_kind:'render',media_key:'story.mp4'}]};
beforeEach(()=>{
  vi.useFakeTimers();
  vi.spyOn(document,'hidden','get').mockReturnValue(false);
  vi.spyOn(HTMLMediaElement.prototype,'play').mockResolvedValue();
  vi.spyOn(HTMLMediaElement.prototype,'pause').mockImplementation(()=>{});
});
afterEach(()=>{cleanup();vi.useRealTimers();vi.restoreAllMocks();vi.unstubAllGlobals()});

describe.each([
  ['Core',()=>render(<CampaignCreative promotion={promotion}/>)],
  ['Business preview',()=>render(<CorePromotionPreview headline={promotion.headline} message={promotion.message} mediaUrl={movie.media_url} mediaType={movie.media_type} gallery={photos}/>)],
])('%s media carousel',(_,mount)=>{
  it('plays all five photos and the entire movie, then loops without picture controls',()=>{
    mount();
    for(let i=0;i<5;i++){
      fireEvent.load(screen.getByAltText(`Photo ${i}`));
      act(()=>vi.advanceTimersByTime(5000));
    }
    const video=document.querySelector('video');
    expect(video?.getAttribute('src')).toBe(movie.media_url);
    expect(video.muted).toBe(true);
    expect(video.playsInline).toBe(true);
    expect(video.loop).toBe(false);
    // The movie advances on its end event, never a fixed timer that cuts it off.
    act(()=>vi.advanceTimersByTime(30000));
    expect(document.querySelector('video')).toBe(video);
    fireEvent.ended(video);
    expect(screen.getByAltText('Photo 0')).toBeTruthy();
    expect(screen.queryByRole('button',{name:'Next picture'})).toBeNull();
    expect(document.querySelector('.pruvs-gallery-count')).toBeNull();
  });
});

it('does not duplicate the movie when the preview already includes it in the gallery',()=>{
  expect(campaignMediaAssets(movie,[...photos,movie])).toHaveLength(6);
});

it('swipes between photos and the movie without moving the surrounding campaign carousel',()=>{
  vi.stubGlobal('PointerEvent',class extends MouseEvent{
    constructor(type,options={}){
      super(type,options);
      this.pointerType=options.pointerType||'touch';this.pointerId=options.pointerId||1;
    }
  });
  const outerSwipe=vi.fn();
  render(<div onPointerUp={outerSwipe}><CampaignGallery assets={[photos[0],movie]}/></div>);
  const carousel=screen.getByRole('group',{name:'Campaign media'});
  const swipe=(x,y)=>{
    fireEvent.pointerDown(carousel,{pointerType:'touch',pointerId:1,clientX:150,clientY:100});
    fireEvent.pointerUp(carousel,{pointerType:'touch',pointerId:1,clientX:x,clientY:y});
  };
  swipe(50,105);
  expect(document.querySelector('video')?.getAttribute('src')).toBe(movie.media_url);
  swipe(250,105);
  expect(screen.getByAltText('Photo 0')).toBeTruthy();
  swipe(140,200); // Vertical scrolling never changes media.
  expect(screen.getByAltText('Photo 0')).toBeTruthy();
  swipe(250,105); // Backward wrap reaches the movie again.
  expect(document.querySelector('video')?.getAttribute('src')).toBe(movie.media_url);
  expect(outerSwipe).not.toHaveBeenCalled();
});

it('rejects non-HTTPS and unsupported public movie or image sources',()=>{
  for(const media_url of ['http://media.example.test/movie.mp4','javascript:alert(1)','blob:local-preview']){
    expect(hasCampaignCreative({...movie,media_url})).toBe(false);
  }
  expect(hasCampaignCreative({...movie,media_type:'text/html'})).toBe(false);
});

it('lets the user pause and resume the carousel',()=>{
  render(<CampaignGallery assets={photos}/>);
  fireEvent.load(screen.getByAltText('Photo 0'));
  fireEvent.click(screen.getByRole('button',{name:'Pause carousel'}));
  act(()=>vi.advanceTimersByTime(30000));
  expect(screen.getByAltText('Photo 0')).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:'Play carousel'}));
  act(()=>vi.advanceTimersByTime(5000));
  expect(screen.getByAltText('Photo 1')).toBeTruthy();
});

it('respects reduced motion and permits explicit playback',()=>{
  vi.stubGlobal('matchMedia',()=>({matches:true}));
  render(<CampaignGallery assets={photos}/>);
  fireEvent.load(screen.getByAltText('Photo 0'));
  act(()=>vi.advanceTimersByTime(30000));
  expect(screen.getByAltText('Photo 0')).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:'Play carousel'}));
  act(()=>vi.advanceTimersByTime(5000));
  expect(screen.getByAltText('Photo 1')).toBeTruthy();
});

it('exposes native video controls if the browser blocks autoplay',async()=>{
  HTMLMediaElement.prototype.play.mockRejectedValue(new Error('Autoplay blocked'));
  await act(async()=>render(<CampaignGallery assets={[movie]}/>));
  expect(document.querySelector('video').controls).toBe(true);
});

it('keeps the movie format, its link and all source photos when reopening and saving a draft',async()=>{
  vi.useRealTimers();
  const fetchMock=vi.fn(async(url,options={})=>{
    let data={};
    if(url.endsWith('/promotions'))data=[promotion];
    if(options.method==='PATCH')data=promotion;
    return {ok:true,json:async()=>data};
  });
  vi.stubGlobal('fetch',fetchMock);
  render(<PromotionConsole token="test" programs={[{id:'program',status:'published',title:'Coffee loyalty',reward_minor:500,min_purchase_minor:100,stamps_required:3}]} initialView="library"/>);
  fireEvent.click(await screen.findByRole('button',{name:'Edit'}));
  expect(screen.getByLabelText('Creative format').value).toBe('mp4');
  for(let step=1;step<4;step++)fireEvent.click(screen.getByRole('button',{name:'Continue'}));
  expect(screen.getByRole('link',{name:'Open movie'}).getAttribute('href')).toBe(movie.media_url);
  fireEvent.click(screen.getByRole('button',{name:'Update promotion draft'}));
  await screen.findByRole('heading',{name:'My campaigns'});
  const saved=fetchMock.mock.calls.find(([,options])=>options?.method==='PATCH');
  const body=JSON.parse(saved[1].body);
  expect(body.headline).toBe(promotion.headline);
  expect(body.message).toBe(promotion.message);
  expect(body.media_url).toBe(movie.media_url);
  expect(body.media_type).toBe('video/mp4');
  expect(body.gallery_keys).toEqual(photos.map(p=>p.media_key));
  expect(body.rendered_media_key).toBe('story.mp4');
  expect(fetchMock.mock.calls.some(([url])=>url.endsWith('/media/render'))).toBe(false);
});

it('allows immediate movie selection without dropping the gallery',()=>{
 render(<CampaignGallery assets={[...photos,movie]} mediaControls/>);
 fireEvent.click(screen.getByRole('button',{name:'Play story'}));
 expect(document.querySelector('video')?.getAttribute('src')).toBe(movie.media_url);
 fireEvent.click(screen.getByRole('button',{name:'Next media'}));
 expect(screen.getByAltText('Photo 0')).toBeTruthy();
});
it('reserves enough Welcome time for every photo and the story',async()=>{
 const {campaignDwell}=await import('./CampaignCarousel');
 expect(campaignDwell(promotion)).toBeGreaterThan(31000);
 expect(campaignDwell({})).toBe(8000);
});

it.each([
  ['Short video',photos],
  ['Picture 1',photos.slice(1)],
  ['Picture 3',photos.filter((_,i)=>i!==2)],
])('detaches %s from the preview and saves only the remaining draft media',async(name,remaining)=>{
  vi.useRealTimers();
  const api=vi.fn(async url=>({ok:true,json:async()=>url.endsWith('/promotions')?[promotion]:{}}));
  vi.stubGlobal('fetch',api);
  render(<PromotionConsole token="test" programs={[{id:'program',status:'published',title:'Coffee loyalty',reward_minor:500,min_purchase_minor:100,stamps_required:3}]} initialView="library"/>);
  fireEvent.click(await screen.findByRole('button',{name:'Edit'}));
  for(let i=1;i<4;i++)fireEvent.click(screen.getByRole('button',{name:'Continue'}));
  fireEvent.click(screen.getByRole('button',{name:'Remove '+name}));
  expect(screen.queryByRole('link',{name:'Open movie'})).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'Update promotion draft'}));
  await screen.findByRole('heading',{name:'My campaigns'});
  const saved=api.mock.calls.find(([,options])=>options?.method==='PATCH');
  const body=JSON.parse(saved[1].body);
  expect(body.gallery_keys).toEqual(remaining.map(p=>p.media_key));
  expect(body.media_url).toBe(remaining[0].media_url);
  expect(body.rendered_media_key).toBeNull();
  expect(api.mock.calls.some(([,options])=>options?.method==='DELETE')).toBe(false);
});

it('previews each customer placement and never enables a real join',()=>{
  render(<CorePromotionPreview program={{stamps_required:2,min_purchase_minor:500,reward_minor:100,currency:'RON'}}
    merchantName="Cafe" storeName="Central" headline={promotion.headline} message={promotion.message}
    mediaUrl={movie.media_url} mediaType={movie.media_type} gallery={photos}/>);
  expect(document.querySelector('.home-feature')).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:'Rewards'}));
  expect(screen.getByRole('button',{name:'Join promoted program'}).disabled).toBe(true);
  fireEvent.click(screen.getByRole('button',{name:'Short video'}));
  expect(document.querySelector('video').getAttribute('src')).toBe(movie.media_url);
  for(const name of ['Compact','Full card']){
    fireEvent.click(screen.getByRole('button',{name}));
    expect(document.querySelector('.pruvs-campaign-creative')).toBeTruthy();
    expect(Boolean(document.querySelector('.pruvs-campaign-creative-compact'))).toBe(name==='Compact');
  }
});
