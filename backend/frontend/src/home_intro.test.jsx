import React from 'react';
import {afterEach,describe,it,expect,vi} from 'vitest';
import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import {HomeWelcome} from './professional/BrandExperience';
import PromotionsPreview from './PromotionsPreview';
import {setLanguage} from './i18n';
import {request} from './api';
vi.mock('./api',()=>({request:vi.fn()}));
const offers=['Brașov','Sinaia','Cluj'].map((store_name,i)=>({
  id:'campaign'+i,program_id:'program'+i,store_name,merchant_name:'Café',headline:'Reward '+i,
  min_purchase_minor:3000,reward_minor:1200,currency:'RON',stamps_required:3
}));
function mount(){
  request.mockResolvedValue(offers);
  return render(<MemoryRouter><HomeWelcome user={{name:'Ana Pop'}}><PromotionsPreview/></HomeWelcome></MemoryRouter>);
}
afterEach(()=>{cleanup();vi.restoreAllMocks();vi.unstubAllGlobals();setLanguage('en')});
describe('Home discovery',()=>{
  it('keeps scan visible and navigates a single featured campaign even on desktop',async()=>{
    vi.stubGlobal('innerWidth',1500);
    mount();
    const region=await screen.findByRole('region',{name:'Merchant loyalty promotions'});
    expect(screen.getByRole('link',{name:'Scan a receipt'}).getAttribute('href')).toBe('/upload');
    expect(region.querySelectorAll('.campaign-carousel-slide')).toHaveLength(1);
    fireEvent.keyDown(region,{key:'ArrowRight'});
    expect(screen.getByRole('link',{name:'See loyalty program'}).getAttribute('href')).toBe('/rewards?program=program1');
    fireEvent.keyDown(region,{key:'ArrowLeft'});
    expect(screen.getByText('Reward 0')).toBeTruthy();
  });
  it('finds Romanian cities without diacritics and keeps original program identifiers',async()=>{
    setLanguage('ro');mount();
    fireEvent.click(await screen.findByRole('button',{name:'Caută oferte'}));
    fireEvent.change(screen.getByRole('searchbox'),{target:{value:'brasov'}});
    fireEvent.click(screen.getByRole('button',{name:/Brașov.*Reward 0/}));
    expect(screen.getByRole('link',{name:'Vezi programul'}).getAttribute('href')).toBe('/rewards?program=program0');
    expect(screen.getByRole('link',{name:'Hartă'})).toBeTruthy();
  });
  it('does not request location until selected and provides a fallback when denied',async()=>{
    const locate=vi.fn((ok,fail)=>fail());
    vi.stubGlobal('navigator',{...navigator,geolocation:{getCurrentPosition:locate}});
    mount();
    const button=await screen.findByRole('button',{name:'Near me'});
    expect(locate).not.toHaveBeenCalled();
    fireEvent.click(button);
    expect(locate).toHaveBeenCalledTimes(1);
    expect(screen.getByRole('searchbox')).toBeTruthy();
    expect(screen.getByText(/Location unavailable/)).toBeTruthy();
  });
});
