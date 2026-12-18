import React from 'react';
import {afterEach,beforeEach,it,expect,vi} from 'vitest';
import {act,cleanup,render,screen,fireEvent,waitFor} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import {Context} from './common';
import {Upload} from './Receipts';
import {BiometricGate} from './BiometricUnlock';

const native=vi.hoisted(()=>({authenticate:vi.fn(),resumeState:vi.fn(),listener:null}));
vi.mock('../../../mobile/capacitor/node_modules/@capacitor/core/dist/index.js',()=>({
 Capacitor:{getPlatform:()=> 'android',isNativePlatform:()=>true},
 registerPlugin:name=>name==='App'?{
   getState:async()=>({isActive:true}),
   addListener:async(_,listener)=>{native.listener=listener;return {remove(){}}}
 }:{...native,check:async()=>({strongBiometryIsAvailable:true})}
}));
vi.mock('../../../mobile/capacitor/node_modules/@aparajita/capacitor-biometric-auth',()=>({
 BiometricAuth:{},AndroidBiometryStrength:{strong:3}
}));
vi.mock('./api',async original=>({...await original(),request:async()=>({user:{id:42}})}));
beforeEach(()=>{
 URL.createObjectURL=vi.fn(()=> 'blob:receipt');
 URL.revokeObjectURL=vi.fn();
 native.resumeState.mockResolvedValue({lock:false});
 native.authenticate.mockResolvedValue({});
 localStorage.setItem('pruvs-biometric-lock:42','1');
});
afterEach(()=>{cleanup();vi.resetAllMocks();localStorage.clear();sessionStorage.clear()});
const show=()=>render(<MemoryRouter initialEntries={['/upload']}><Context.Provider value={{user:{id:42},language:'en',membership:{plan:'plus'}}}><BiometricGate><Upload/></BiometricGate></Context.Provider></MemoryRouter>);
const active=isActive=>act(async()=>native.listener({isActive}));
const pick=node=>fireEvent.change(node,{target:{files:[new File(['jpeg'],'bill.jpg',{type:'image/jpeg'})]}});
for(const label of ['Take a receipt photo','Choose receipt file']){
 it('keeps '+label+' attached until Android delivers the result',async()=>{
   show();
   const input=await screen.findByLabelText(label);
   expect(native.authenticate).toHaveBeenCalledTimes(1);
   await active(false);
   expect(input.isConnected).toBe(true);
   pick(input);
   await active(true);
   expect(screen.getByLabelText(label)).toBe(input);
   expect(screen.getByText('Receipt selected')).toBeTruthy();
   expect(native.authenticate).toHaveBeenCalledTimes(1);
   expect(URL.revokeObjectURL).not.toHaveBeenCalled();
 });
}
it('hides the scan on timeout or screen lock and restores it after retry',async()=>{
 show();
 const input=await screen.findByLabelText('Take a receipt photo');
 pick(input);
 await active(false);
 native.resumeState.mockResolvedValueOnce({lock:true});
 native.authenticate.mockRejectedValueOnce(Error('cancelled'));
 await active(true);
 await screen.findByText(/Unlock failed/);
 expect(input.closest('[hidden][inert]')).toBeTruthy();
 expect(URL.revokeObjectURL).not.toHaveBeenCalled();
 fireEvent.click(screen.getByText('Unlock with biometrics'));
 await waitFor(()=>expect(input.closest('[hidden]')).toBeNull());
 expect(screen.getByLabelText('Take a receipt photo')).toBe(input);
 expect(screen.getByText('Receipt selected')).toBeTruthy();
});
it('does not mount protected routes after a cold launch until verification succeeds',async()=>{
 native.authenticate.mockRejectedValueOnce(Error('cancelled'));
 show();
 await screen.findByText(/Unlock failed/);
 expect(document.querySelector('input[type=file]')).toBeNull();
});
