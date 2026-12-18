import React from 'react';
import {afterEach,it,expect,vi} from 'vitest';
import {cleanup,render,screen,fireEvent,waitFor} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import {Context} from './common';
import Account from './Account';
import {request} from './api';

vi.mock('./api',async importOriginal=>{
  const original=await importOriginal();
  return {...original,request:vi.fn(async path=>{
    if(path==='/auth/social/accounts')return {accounts:{unexpected:true}};
    if(path==='/auth/social/providers')return {providers:{unexpected:true}};
    return [];
  })};
});
vi.mock('./BiometricUnlock.jsx',()=>({BiometricSettings:()=>{throw new TypeError('native plugin fixture');}}));
vi.mock('./NativeNotifications.jsx',()=>({default:()=>{throw new TypeError('native notification fixture');}}));
vi.mock('./Membership',()=>({default:()=>null}));
vi.mock('./CompanyProfiles',()=>({default:()=>null}));
vi.mock('./TripProfiles',()=>({TripProfilesDialog:()=>null}));
vi.mock('./PaymentProfiles',()=>({default:()=>null}));
vi.mock('./professional/SupportDiagnostics',()=>({default:()=>null}));
afterEach(()=>{cleanup();vi.restoreAllMocks();});
it('preserves Android account profile despite invalid social data and failing native sections',async()=>{
  vi.spyOn(console,'error').mockImplementation(()=>{});
  render(<MemoryRouter initialEntries={['/account']}><Context.Provider value={{
    user:{id:11,name:'QA User',username:'qa',email:'qa@example.test'},
    config:{passkeys:false},language:'en',refresh:vi.fn(),accept:vi.fn(),logout:vi.fn()
  }}><Account/></Context.Provider></MemoryRouter>);
  expect(screen.getByRole('heading',{name:'Your account'})).toBeTruthy();
  await waitFor(()=>expect(request).toHaveBeenCalledWith('/auth/social/accounts'));
  fireEvent.click(screen.getByRole('button',{name:/connected social accounts/i}));
  expect(screen.getByRole('button',{name:'Save profile'})).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:/account security/i}));
  expect(screen.getByText('This account section is temporarily unavailable.')).toBeTruthy();
  expect(screen.getByRole('button',{name:'Save profile'})).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:/notifications & preferences/i}));
  expect(screen.getAllByText('This account section is temporarily unavailable.')).toHaveLength(2);
  expect(screen.getByRole('button',{name:'Save profile'})).toBeTruthy();
});
