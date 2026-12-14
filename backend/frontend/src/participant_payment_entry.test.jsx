import React from 'react';
import {afterEach,describe,it,expect,vi} from 'vitest';
import {cleanup,render,screen,fireEvent,within} from '@testing-library/react';
import ParticipantPayment from './professional/ParticipantPayment';
import {setLanguage} from './i18n';
const mine={participant_id:2,role:'participant',total:45,payment_status:'unpaid'};
const data={status:'open',currency:'RON',owner_payment_details:{iban:'RO00TEST',recipient_name:'Owner',payment_link:'https://example.com/pay'}};
afterEach(()=>{cleanup();setLanguage('en');});
describe('participant payment entry point',()=>{
 it('shows both disabled payment actions before settlement then unlocks them',()=>{
  const {rerender}=render(<ParticipantPayment data={data} mine={mine}/>);
  expect(screen.getByRole('button',{name:'Pay'}).disabled).toBe(true);
  expect(screen.getByRole('button',{name:'I paid'}).disabled).toBe(true);
  expect(screen.getByText('Waiting for the owner to close the bill')).toBeTruthy();
  rerender(<ParticipantPayment data={{...data,status:'settled'}} mine={mine}/>);
  expect(screen.getByRole('button',{name:'Pay'}).disabled).toBe(false);
  expect(screen.getByRole('button',{name:'I paid'}).disabled).toBe(false);
  fireEvent.click(screen.getByRole('button',{name:'Pay'}));
  expect(screen.getByRole('link',{name:'Open payment link'})).toBeTruthy();
 });
 it('opens payment options from a reminder without initiating or reporting payment',()=>{
  const onAction=vi.fn();
  const {rerender}=render(<ParticipantPayment data={data} mine={mine} focusRequest="reminder-1" onAction={onAction}/>);
  expect(screen.getByRole('button',{name:'Pay'}).disabled).toBe(true);
  rerender(<ParticipantPayment data={{...data,status:'settled'}} mine={mine} focusRequest="reminder-1" onAction={onAction}/>);
  expect(screen.getByRole('link',{name:'Open payment link'})).toBeTruthy();
  expect(onAction).not.toHaveBeenCalled();
 });
 it('only reports a chosen method after participant action',()=>{
  const onAction=vi.fn();
  render(<ParticipantPayment data={{...data,status:'settled'}} mine={mine} onAction={onAction}/>);
  fireEvent.click(screen.getByRole('button',{name:'I paid'}));
  expect(onAction).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button',{name:'I paid in cash'}));
  expect(onAction).toHaveBeenCalledWith('payment',{method:'cash',paid:true});
 });
 it('distinguishes reported and owner confirmed payments',()=>{
  const {rerender}=render(<ParticipantPayment data={{...data,status:'settled'}} mine={{...mine,payment_status:'paid'}}/>);
  expect(screen.getByText('Payment reported')).toBeTruthy();
  expect(screen.getByRole('button',{name:'Withdraw my payment report'})).toBeTruthy();
  rerender(<ParticipantPayment data={{...data,status:'settled'}} mine={{...mine,payment_status:'received'}}/>);
  expect(screen.getByText('Payment confirmed by owner')).toBeTruthy();
  expect(screen.queryByRole('button',{name:'Withdraw my payment report'})).toBeNull();
 });
});
