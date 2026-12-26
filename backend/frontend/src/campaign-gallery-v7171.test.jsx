import React from 'react';
import {render,screen,fireEvent,cleanup,act} from '@testing-library/react';
import {afterEach,beforeEach,describe,it,expect,vi} from 'vitest';
import CampaignGallery from './CampaignGallery.jsx';
import CampaignCreative,{hasCampaignCreative} from './CampaignCreative.jsx';
import {livePromotions} from './CampaignCarousel.jsx';
beforeEach(()=>{vi.useFakeTimers();vi.spyOn(document,'hidden','get').mockReturnValue(false)});
afterEach(()=>{cleanup();vi.useRealTimers();vi.restoreAllMocks()});
const assets=['a','b','c'].map(id=>({media_url:'https://media.example.test/'+id+'.jpg',media_type:'image/jpeg',media_alt:id}));
describe('campaign gallery',()=>{
  it('automatically rotates pictures without arrows, thumbnails or numbers',()=>{
    render(<CampaignGallery assets={assets}/>);
    expect(screen.getByAltText('a')).toBeTruthy();
    fireEvent.load(screen.getByAltText('a'));
    act(()=>vi.advanceTimersByTime(5000));
    expect(screen.getByAltText('b')).toBeTruthy();
    fireEvent.load(screen.getByAltText('b'));
    act(()=>vi.advanceTimersByTime(5000));
    expect(screen.getByAltText('c')).toBeTruthy();
    fireEvent.load(screen.getByAltText('c'));
    act(()=>vi.advanceTimersByTime(5000));
    expect(screen.getByAltText('a')).toBeTruthy();
    expect(screen.queryByRole('button',{name:'Next picture'})).toBeNull();
    expect(document.querySelector('.pruvs-gallery-controls')).toBeNull();
    expect(document.querySelector('.pruvs-gallery-count')).toBeNull();
  });
  it('hides gallery navigation for one photo',()=>{
    render(<CampaignGallery assets={assets.slice(0,1)}/>);
    expect(screen.queryByRole('button',{name:'Next picture'})).toBeNull();
  });
  it('filters explicitly unavailable campaigns',()=>{
    expect(livePromotions([{id:'a',program_id:'p',is_live:false},{id:'b',program_id:'p',receipt_activation_ready:false},{id:'c',program_id:'p',is_live:true}]).map(x=>x.id)).toEqual(['c']);
  });
  it('renders a campaign creative from its gallery when the cover URL is absent',()=>{
    const promotion={headline:'Lunch',message:'Visit us',merchant_name:'Cafe',gallery:assets};
    expect(hasCampaignCreative(promotion)).toBe(true);
    render(<CampaignCreative promotion={promotion}/>);
    expect(screen.getByAltText('a')).toBeTruthy();
    expect(screen.queryByRole('button',{name:'Next picture'})).toBeNull();
    expect(screen.getByRole('button',{name:'Pause carousel'})).toBeTruthy();
  });
});


import CampaignCarousel,{homeColumns} from './CampaignCarousel.jsx';
it('fits phone-sized widgets in the measured Home row and steps horizontally',()=>{
  expect([320,599,600,908,1216,2000].map(homeColumns)).toEqual([1,1,2,3,4,4]);
  let resize;
  vi.stubGlobal('ResizeObserver',class {
    constructor(fn){resize=fn}
    observe(){}
    disconnect(){}
  });
  try {
    const campaigns=['A','B','C','D'].map(id=>({id}));
    const home={assets:()=>[],open:vi.fn(),close:vi.fn(),toggle:vi.fn()};
    const {container}=render(<CampaignCarousel campaigns={campaigns} home={home} spotlight
      label="Offers" renderCampaign={p=><span>{p.id}</span>}/>);
    const ids=()=>Array.from(container.querySelectorAll('[data-campaign-id]'),node=>node.dataset.campaignId);
    act(()=>resize([{contentRect:{width:980}}]));
    expect(ids()).toEqual(['A','B','C']);
    fireEvent.click(screen.getByRole('button',{name:'Next campaign'}));
    expect(ids()).toEqual(['B','C','D']);
    fireEvent.keyDown(screen.getByRole('region'),{key:'ArrowLeft'});
    expect(ids()).toEqual(['A','B','C']);
    act(()=>resize([{contentRect:{width:390}}]));
    expect(ids()).toEqual(['A']);
    act(()=>resize([{contentRect:{width:1300}}]));
    expect(ids()).toHaveLength(4);
    expect(screen.queryByRole('button',{name:'Next campaign'})).toBeNull();
  } finally {vi.unstubAllGlobals()}
});

// Exercise the actual Home grid in Chromium on runners that provide it.
// jsdom alone cannot measure container queries or grid tracks.
it.skipIf(!process.env.CHROME_BIN && !process.env.GITHUB_ACTIONS)('keeps Home campaigns in a single bounded row in Chrome',async()=>{
  const {execFileSync}=await import('node:child_process');
  const {mkdtempSync,writeFileSync,readFileSync,rmSync,existsSync}=await import('node:fs');
  const {tmpdir}=await import('node:os');
  const {join}=await import('node:path');
  const chrome=process.env.CHROME_BIN||'/usr/bin/google-chrome';
  if(!existsSync(chrome))return;
  const dir=mkdtempSync(join(tmpdir(),'pruvs-widget-'));
  try{
    const css=['campaign-carousel','panorama','paper-studio'].map(name=>readFileSync('src/'+name+'.css','utf8')).join('\n');
    const fixtures=[320,390,680,820,1024,1280,1440,1920].flatMap(width=>[1,8].map(total=>{
      const n=Math.min(total,homeColumns(width-20));
      return '<div class="welcome-stage home-dashboard-v2" style="container-type:inline-size;width:'+width+'px"><div class="intro-shell paper-arrival"><div class="welcome-copy"><div class="welcome-campaign-slot"><section class="home-discovery home-stories" data-tools="closed"><div class="campaign-carousel" data-home-row="true"><div class="campaign-carousel-touch-area"><div class="campaign-carousel-viewport" style="--campaigns-visible:'+n+'">'+
        '<div class="campaign-carousel-slide"><article class="home-feature"><div class="feature-visual">Offer</div><div class="feature-copy">View offer</div></article></div>'.repeat(n)+
        '</div></div></div></section></div></div></div></div>';
    })).join('');
    const file=join(dir,'row.html');
    writeFileSync(file,'<!doctype html><style>*{box-sizing:border-box}'+css+'*{animation:none!important}</style><div class="paper-core"><main id="main-content">'+fixtures+'</main></div><script>'+
      'const rows=[...document.querySelectorAll(".campaign-carousel-viewport")];'+
      'document.body.dataset.pass=rows.length===16&&rows.every(row=>row.scrollWidth<=row.clientWidth+1&&[...row.children].every(card=>card.offsetTop===row.firstElementChild.offsetTop&&card.offsetWidth>=270&&card.offsetWidth<=400&&(row.clientWidth<600||card.querySelector(".feature-copy").offsetWidth>1)));</script>');
    const result=execFileSync(chrome,['--headless','--disable-gpu','--no-sandbox','--disable-background-networking','--user-data-dir='+dir+'/profile','--dump-dom','file://'+file],{encoding:'utf8',timeout:15000});
    expect(result).toContain('data-pass="true"');
  } finally {rmSync(dir,{recursive:true,force:true})}
},20000);
