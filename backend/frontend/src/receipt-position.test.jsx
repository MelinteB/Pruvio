import React from 'react';
import {afterEach,expect,it,vi} from 'vitest';
import {cleanup,fireEvent,render,screen,act} from '@testing-library/react';
import CustomerReceiptCode from './CustomerReceiptCode';
import {send,request} from './api';
import {getLocalReceipt} from './localReceipts';
import {point,savedPosition} from './receiptPosition';
vi.mock('./api',()=>({send:vi.fn(),request:vi.fn()}));
vi.mock('./localReceipts',()=>({getLocalReceipt:vi.fn()}));
const here={latitude:44.42,longitude:26.1};
const change=(key,value)=>fireEvent.change(screen.getByLabelText(key),{target:{value}});
const submit=()=>screen.getByRole('button',{name:'Submit receipt'});
afterEach(()=>{cleanup();vi.resetAllMocks();vi.unstubAllGlobals()});
async function open(getCurrentPosition,allow_manual=true){
 vi.stubGlobal('navigator',{geolocation:{getCurrentPosition}});
 request.mockResolvedValue({eligible:true,location:{required:true,store:here,radius_m:500,allow_manual}});
 send.mockResolvedValue({});
 render(<CustomerReceiptCode caseId={4} userId={6} programs={[{program:{id:'test',title:'Lunch'}}]}/>);
 fireEvent.click(screen.getByText('Add receipt to campaign'));
 await screen.findByLabelText('Latitude');
 fireEvent.click(screen.getByRole('checkbox'));
}
it('prefills from GPS and sends a corrected coordinate separately',async()=>{
 await open(ok=>ok({coords:here}));
 await screen.findByDisplayValue('44.42');
 change('Longitude','26,101');
 fireEvent.click(submit());
 await screen.findByText('Add receipt to campaign');
 expect(send.mock.calls[0][1]).toMatchObject({...here,longitude:26.101,gps:here,location_source:'manual'});
});
it('handles denied permission, blanks, invalid range, distance and manual entry',async()=>{
 await open((_,fail)=>fail());
 expect(submit().disabled).toBe(true);
 change('Latitude','44.42');change('Longitude','181');
 expect(submit().disabled).toBe(true);
 change('Longitude','27');expect(submit().disabled).toBe(true);
 change('Longitude','26.1');expect(submit().disabled).toBe(false);
 expect(point({latitude:' ',longitude:'0'})).toBeNull();
});
it('ignores stale callbacks and requires the original reading in strict mode',async()=>{
 let finish;
 await open(ok=>{finish=ok},false);
 change('Latitude','44.421');change('Longitude','26.1');
 await act(async()=>finish({coords:here}));
 expect(screen.getByLabelText('Latitude').value).toBe('44.421');
 expect(submit().disabled).toBe(true);
});
it('uses the saved scan without requesting a new fix',async()=>{
 getLocalReceipt.mockResolvedValue({position:here});
 const gps=vi.fn();
 await open(gps);
 expect(await screen.findByText('Saved scan GPS')).toBeTruthy();
 expect(gps).not.toHaveBeenCalled();
});

it('keeps scan edits separate from the original GPS reading',async()=>{
 const saved=savedPosition({...here,longitude:'26,101',source:'manual',gps:here});
 expect(saved.gps).toEqual(here);
 getLocalReceipt.mockResolvedValue({position:saved});
 const locate=vi.fn();
 await open(locate,false);
 await screen.findByDisplayValue('26.101');
 expect(locate).not.toHaveBeenCalled();
 fireEvent.click(submit());
 await screen.findByText('Add receipt to campaign');
 expect(send.mock.calls[0][1]).toMatchObject({longitude:26.101,gps:here,location_source:'manual'});
});
