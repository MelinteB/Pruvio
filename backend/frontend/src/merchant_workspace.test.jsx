import React from 'react';
import {afterEach,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import {Context} from './common';
import BillsManager from './BillsManager';
import {request,setIdentity} from './api';
import {Mark} from './Motion';
const reply=data=>({ok:true,json:async()=>data});
afterEach(()=>{cleanup();vi.unstubAllGlobals()});
it('loads only merchant totals until expansion and never grants receipt access by bill role',async()=>{
 const fetch=vi.fn(async path=>path.includes('group_key=abc')?
   reply({count:1,bills:[{session_id:1,case_id:7,role:'owner',source_owned:false,token:'demo',status:'open',payment_status:'paid',bill_total:42,currency:'EUR',my_total:21}]}):
   reply({count:1,groups:[{key:'abc',name:'Nord',count:1,totals:{EUR:'42'}}]}));
 vi.stubGlobal('fetch',fetch);
 render(<MemoryRouter><Context.Provider value={{user:{id:45}}}><BillsManager/></Context.Provider></MemoryRouter>);
 const header=await screen.findByRole('button',{name:/Nord/});
 expect(fetch).toHaveBeenCalledTimes(1);
 fireEvent.click(header);
 expect((await screen.findByTitle('Open bill')).getAttribute('href')).toBe('/bill/demo');
 expect(fetch).toHaveBeenCalledTimes(2);
 expect(screen.queryByText('View receipt')).toBeNull();
 expect(screen.getByText('Payment reported')).toBeTruthy();
 fireEvent.click(header);
 expect(screen.queryByTitle('Open bill')).toBeNull();
});
it('deduplicates concurrent reads only within the current session',async()=>{
 const fetch=vi.fn(async()=>reply({}));vi.stubGlobal('fetch',fetch);
 const a=request('/home-activity');const b=request('/home-activity');
 expect(a).toBe(b);setIdentity({user:{id:2}});
 const fresh=request('/home-activity');
 expect(fresh).not.toBe(a);
 await Promise.all([
  expect(a).rejects.toMatchObject({code:'session_changed'}),
  expect(b).rejects.toMatchObject({code:'session_changed'}),
  expect(fresh).resolves.toEqual({})
 ]);
 await request('/home-activity');
 expect(fetch).toHaveBeenCalledTimes(3);
 setIdentity(null);
});
it('gives key workspaces different silhouettes',()=>{
 const kinds=['home','history','bills','receipt','account','projects','expenses','wallet','report','login','rewards','split','inbox','subscription'];
 const {container}=render(<>{kinds.map(k=><Mark key={k} kind={k}/>)}</>);
 expect(new Set([...container.querySelectorAll('.form-base')].map(p=>p.getAttribute('d'))).size).toBe(kinds.length);
});


it('distinguishes account settings, voucher and verification motion without decorative stars',()=>{
 const kinds=['account-profile','account-contact','account-payments','account-membership','voucher','notifications','preferences','companies','account-support','otp','reset'];
 const {container}=render(<>{kinds.map(k=><Mark key={k} kind={k}/>)}</>);
 const scenes=[...container.querySelectorAll('.motion-mark')].map(e=>e.dataset.scene);
 expect(new Set(scenes).size).toBe(kinds.length);
 expect(scenes.every(Boolean)).toBe(true);
 expect(container.querySelector('.motion-spark')).toBeNull();
});
