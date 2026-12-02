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
