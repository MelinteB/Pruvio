import React from 'react';
import {afterEach,it,expect,vi} from 'vitest';
import {cleanup,render,screen} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import {campaignMediaAssets} from './CampaignGallery';
import {livePromotions} from './CampaignCarousel';
import HomeCampaignBoundary from './HomeCampaignBoundary';
import HomeActivity from './professional/HomeActivity';
import {groupHistory} from './Receipts';
afterEach(()=>{cleanup();vi.restoreAllMocks();});
it('handles null and malformed campaign galleries without losing the primary image',()=>{
 const image={media_type:'image/png',media_url:'https://example.test/a.png'};
 for(const gallery of [null,undefined,{},'bad',[null,{},image]])expect(campaignMediaAssets(image,gallery)).toEqual([image]);
 expect(livePromotions([null,{},false,{id:'a',program_id:'b',status:'published'}])).toHaveLength(1);
});
it('ignores malformed receipt records and group order without throwing',()=>{
 expect(groupHistory({receipts:[null,{case_id:1}],bills:[null],group_order:{}})).toHaveLength(1);
 expect(groupHistory({receipts:{},bills:'bad'})).toEqual([]);
});
it('keeps scan access when a campaign component crashes',()=>{
 vi.spyOn(console,'error').mockImplementation(()=>{});
 function Broken(){throw new TypeError('fixture');}
 render(<MemoryRouter><a href="/upload">Scan a receipt</a><HomeCampaignBoundary><Broken/></HomeCampaignBoundary></MemoryRouter>);
 expect(screen.getByText('Scan a receipt')).toBeTruthy();
 expect(screen.getByText('Retry campaigns')).toBeTruthy();
});
it('renders home with malformed activity arrays',()=>{
 render(<MemoryRouter><HomeActivity data={{bills:{},receipts:[null]}} formatDate={String}/></MemoryRouter>);
 expect(screen.getByText('No open splits.')).toBeTruthy();
 expect(screen.getByText('No receipts in this view.')).toBeTruthy();
});

it('allows explicitly display-only widgets on Home but not in Rewards, and never shows expired drafts',()=>{
 const widget={id:'a',program_id:'b',status:'published',expires_at:'2099-01-01T00:00:00Z',widget_visible:true,is_live:false,receipt_activation_ready:false};
 expect(livePromotions([widget])).toEqual([]);
 expect(livePromotions([widget],{homeWidgets:true})).toEqual([widget]);
 for(const row of [{...widget,status:'paused'},{...widget,expires_at:'2000-01-01T00:00:00Z'},{...widget,widget_visible:false}]){
  expect(livePromotions([row],{homeWidgets:true})).toEqual([]);
 }
});
