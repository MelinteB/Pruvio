import React from 'react';
import {afterEach,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import {Context} from './common';
import Account from './Account';
import {setLanguage} from './i18n';
import {HomeWelcome} from './professional/BrandExperience';
import {Stamps} from './Pocket';

vi.mock('./api',async()=>({...await vi.importActual('./api'),
 request:vi.fn(async path=>path==='/auth/social/providers'?
 {providers:[{id:'google',enabled:true},{id:'linkedin',enabled:false},{id:'yahoo',enabled:true}]}:
 path==='/auth/social/accounts'?{accounts:[{provider:'yahoo',connected_at:'2026-01-02'}]}:[])
}));
afterEach(()=>{cleanup();setLanguage('en')});

it('renders Account with live provider options, skips disabled and linked providers',async()=>{
 setLanguage('ro');
 render(<MemoryRouter initialEntries={['/account#account-social']}><Context.Provider value={{user:{id:5,name:'Ana'},config:{}}}><Account/></Context.Provider></MemoryRouter>);
 const link=await screen.findByRole('link',{name:'Conectează Google'});
 expect(link.getAttribute('href')).toBe('/api/v1/auth/social/google/start?mode=link');
 expect(screen.queryByText(/LinkedIn|Conectează Yahoo/)).toBeNull();
 expect(screen.getByText('Deconectează')).toBeTruthy();
});
it('keeps scan visible alongside a resumable bill',()=>{
 render(<MemoryRouter><HomeWelcome user={{name:'Ana'}} activeBill={{source_name:'Lunch',token:'a/b'}}/></MemoryRouter>);
 expect(screen.getByText(/Continue split/).closest('a').getAttribute('href')).toBe('/bill/a%2Fb');
 expect(screen.getByRole('link',{name:/Scan a receipt/})).toBeTruthy();
});
it('keeps pending receipts distinct from merchant approval',()=>{
 render(<Stamps approved={1} pending={2} target={3} review/>);
 expect(screen.getAllByLabelText('Approved')).toHaveLength(1);
 expect(screen.getAllByLabelText('Under review')).toHaveLength(2);
});


it('uses a distinct clean mark for scan, bills, history and rewards without spark decorations',async()=>{
 const {Mark}=await import('./Motion');
 const {container}=render(<><Mark kind="upload"/><Mark kind="bills"/><Mark kind="history"/><Mark kind="rewards"/></>);
 expect([...container.querySelectorAll('.motion-mark')].map(e=>e.dataset.motion)).toEqual(['scan','split','document','reward']);
 expect(container.querySelector('.motion-spark')).toBeNull();
});


it('separates home campaign artwork from readable offer copy',async()=>{
 const {Feature}=await import('./PromotionsPreview');
 const {container}=render(<MemoryRouter><HomeWelcome user={{name:'Ana'}}><Feature campaign={{id:1,program_id:2,merchant_name:'La Mama',headline:'A Roast Worth Coming Back For',media_url:'https://example.com/logo.png',media_type:'image/png',currency:'RON',stamps_required:2,min_purchase_minor:3000,reward_minor:2000}} onRead={()=>{}}/></HomeWelcome></MemoryRouter>);
 const art=container.querySelector('.home-feature-art');
 const copy=container.querySelector('.feature-image-heading');
 expect(art.querySelector('img')).toBeTruthy();
 expect(art.nextElementSibling).toBe(copy);
 expect(copy.nextElementSibling.className).toBe('feature-terms');
 expect(art.parentElement.className).toBe('feature-visual');
 expect(art.textContent).not.toContain('A Roast Worth Coming Back For');
 expect(copy.textContent).toContain('A Roast Worth Coming Back For');
 expect(screen.getByRole('link',{name:/See loyalty program/}).getAttribute('href')).toBe('/rewards?program=2');
});


it('renders layered independent motion pieces and unique local gradient ids',async()=>{
 const {Mark}=await import('./Motion');
 const {container}=render(<>{['upload','split','history','expenses','wallet','login','history'].map((kind,i)=><Mark key={i} kind={kind}/>)}</>);
 const objects=[...container.querySelectorAll('svg[data-layered="true"]')];
 expect(objects).toHaveLength(7);
 expect(objects.every(el=>el.querySelector('.motion-back')&&el.querySelector('.motion-piece')&&el.getAttribute('aria-hidden')==='true')).toBe(true);
 const ids=[...container.querySelectorAll('linearGradient')].map(e=>e.id);
 expect(new Set(ids).size).toBe(ids.length);
 expect(container.querySelector('.motion-spark')).toBeNull();
});


it('signals real campaign media readiness and retains one canvas for portrait artwork',async()=>{
 const {Feature}=await import('./PromotionsPreview');
 const ready=vi.fn();
 const p={id:1,program_id:2,merchant_name:'Cafe',headline:'Offer',media_url:'https://example.com/portrait.png',media_type:'image/png',currency:'RON',stamps_required:2};
 const {container}=render(<MemoryRouter><Feature campaign={p} onRead={()=>{}} onReady={ready}/></MemoryRouter>);
 const feature=container.querySelector('.home-feature');
 expect(feature.dataset.mediaState).toBe('loading');
 expect(ready).not.toHaveBeenCalled();
 const image=feature.querySelector('img');
 Object.defineProperty(image,'naturalWidth',{value:300});
 Object.defineProperty(image,'naturalHeight',{value:600});
 fireEvent.load(image);
 await waitFor(()=>expect(ready).toHaveBeenCalled());
 expect(feature.dataset.mediaState).toBe('ready');
 expect(feature.hasAttribute('data-contained')).toBe(false);
});
it('does not strand the welcome ribbon on missing campaign artwork',async()=>{
 const {Feature}=await import('./PromotionsPreview');
 const ready=vi.fn();
 const {container}=render(<MemoryRouter><Feature campaign={{id:1,program_id:2,merchant_name:'Cafe',headline:'Offer',currency:'RON',stamps_required:2}} onRead={()=>{}} onReady={ready}/></MemoryRouter>);
 await waitFor(()=>expect(ready).toHaveBeenCalled());
 expect(container.querySelector('.home-feature').dataset.mediaState).toBe('fallback');
});

it('shows merchant branding separately from the campaign picture',async()=>{
 const {Feature}=await import('./PromotionsPreview');
 const {container}=render(<MemoryRouter><Feature campaign={{id:1,program_id:2,merchant_name:'Cafe',store_name:'Central',merchant_logo_url:'https://example.com/logo.png',headline:'Offer',media_url:'https://example.com/photo.jpg',media_type:'image/jpeg',currency:'RON',stamps_required:2}} onRead={()=>{}}/></MemoryRouter>);
 const logo=container.querySelector('.merchant-widget-logo');
 expect(logo.getAttribute('src')).toBe('https://example.com/logo.png');
 expect(container.querySelector('.home-feature-art img').getAttribute('src')).toBe('https://example.com/photo.jpg');
 fireEvent.error(logo);
 expect(container.querySelector('.merchant-widget-initial').textContent).toBe('C');
 expect(screen.getByText('Cafe')).toBeTruthy();
});
