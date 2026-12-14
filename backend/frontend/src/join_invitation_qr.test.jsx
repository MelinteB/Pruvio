import React from 'react';
import {afterEach,describe,it,expect,vi} from 'vitest';
import {cleanup,render,screen,fireEvent,waitFor} from '@testing-library/react';
import {MemoryRouter,Routes,Route} from 'react-router-dom';
import JoinInvitation,{invitationToken} from './professional/JoinInvitation';
import {setLanguage} from './i18n';
afterEach(()=>{cleanup();setLanguage('en');vi.restoreAllMocks();});
function mount(){return render(<MemoryRouter initialEntries={['/join']}><Routes><Route path="/join" element={<JoinInvitation/>}/><Route path="/join/:token" element={<div>Invitation preview</div>}/></Routes></MemoryRouter>);}
describe('QR-first bill join',()=>{
 it('validates same-origin invitation paths without accepting external QR links',()=>{
  expect(invitationToken('https://pruvs.io/join/abc_123','https://pruvs.io')).toBe('abc_123');
  expect(invitationToken('/bill/abc-123','https://pruvs.io')).toBe('abc-123');
  expect(()=>invitationToken('https://other.example/join/abc','https://pruvs.io')).toThrow();
  expect(()=>invitationToken('/projects/join/abc','https://pruvs.io')).toThrow();
 });
 it('shows scanning as the main action and link entry as an expandable fallback',()=>{
  mount();
  expect(screen.getByRole('button',{name:'Scan invitation QR code'}).className).toContain('primary');
  expect(screen.queryByLabelText('Invitation link')).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'Enter invitation link'}));
  fireEvent.change(screen.getByLabelText('Invitation link'),{target:{value:'/join/abc'}});
  fireEvent.click(screen.getByRole('button',{name:'Continue to bill'}));
  expect(screen.getByText('Invitation preview')).toBeTruthy();
 });
 it('opens manual entry if camera is unavailable',async()=>{
  mount();fireEvent.click(screen.getByRole('button',{name:'Scan invitation QR code'}));
  await waitFor(()=>expect(screen.getByLabelText('Invitation link')).toBeTruthy());
 });
 it('localizes the primary action',()=>{setLanguage('ro');mount();expect(screen.getByRole('button',{name:'Scanează codul QR de invitație'})).toBeTruthy();});
});
