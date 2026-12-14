import React from 'react';
import {afterEach,describe,it,expect,vi} from 'vitest';
import {cleanup,render,screen,fireEvent} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import {HomeWelcome} from './professional/BrandExperience';
import HomeActivity from './professional/HomeActivity';
import {setLanguage} from './i18n';
const data={bills:[{token:'abc',status:'open',source_name:'Open merchant',my_total:0,currency:'RON'},{token:'closed',status:'settled',source_name:'Closed merchant'}],receipts:[{case_id:22,merchant_name:'Recent merchant',receipt_total:47.71,currency:'RON',created_at:'2026-11-28'}]};
function width(mobile){vi.stubGlobal('matchMedia',vi.fn(()=>({matches:mobile,addEventListener:vi.fn(),removeEventListener:vi.fn()})))}
function mount(props={}){return render(<MemoryRouter><HomeWelcome user={{name:'Alex'}} activity={<HomeActivity data={data} formatDate={value=>value} {...props}/>}><div data-testid="campaign">Campaign</div></HomeWelcome></MemoryRouter>)}
afterEach(()=>{cleanup();vi.unstubAllGlobals();setLanguage('en')});
describe('Home activity on all screen sizes',()=>{
 it('keeps the original animated campaign together with the welcome on mobile',()=>{
  width(true);mount();
  const open=screen.getByRole('heading',{name:'Open bills'}), recent=screen.getByRole('heading',{name:'Recent receipts'}), campaign=screen.getByTestId('campaign');
  expect(campaign.closest('.intro-shell')).toBe(screen.getByRole('heading',{name:/Welcome back/}).closest('.intro-shell'));
  expect(campaign.compareDocumentPosition(open)&Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  expect(campaign.compareDocumentPosition(recent)&Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  const target=document.getElementById('home-activity');
  target.scrollIntoView=vi.fn();
  fireEvent.click(screen.getByRole('button',{name:'Recent activity'}));
  expect(target.scrollIntoView).toHaveBeenCalledOnce();
  expect(document.activeElement).toBe(target);
  expect(screen.getByRole('link',{name:/Open merchant/}).getAttribute('href')).toBe('/bill/abc');
  expect(screen.getByRole('link',{name:/Recent merchant/}).getAttribute('href')).toBe('/receipt/22');
  expect(screen.queryByText('Closed merchant')).toBeNull();
 });
 it('keeps desktop layout with activity after campaign',()=>{
  width(false);mount();
  expect(screen.getByTestId('campaign').compareDocumentPosition(screen.getByRole('heading',{name:'Open bills'}))&Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  expect(screen.getAllByRole('heading',{name:'Recent receipts'})).toHaveLength(1);
 });
 it('shows empty states and library shortcuts instead of blank home',()=>{
  width(true);mount({data:{bills:[],receipts:[]}});
  expect(screen.getByText('No open splits.')).toBeTruthy();
  expect(screen.getByText('No receipts in this view.')).toBeTruthy();
  expect(screen.getAllByRole('link',{name:'View all'}).map(x=>x.getAttribute('href'))).toEqual(['/bills','/history']);
 });
 it('provides a retry when history fails',()=>{
  width(true);const onRetry=vi.fn();mount({data:null,error:'History unavailable',onRetry});
  fireEvent.click(screen.getByRole('button',{name:'Retry'}));
  expect(onRetry).toHaveBeenCalledOnce();
 });
});
