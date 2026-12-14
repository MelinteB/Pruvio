import React from 'react';
import {afterEach, describe, expect, it, vi} from 'vitest';
import {cleanup, render, screen, fireEvent, within} from '@testing-library/react';
import RoundTable from './professional/RoundTable';
import {BillTimeline, ParticipantShareList, AllocationItemCard, UnassignedSwitch, filterUnassigned, journeyState} from './professional/BillMobileFlow';
import {setLanguage, t} from './i18n';
const people=[
 {participant_id:1,user_id:1,status:'joined',display_name:'Alex Owner',role:'owner',total:50,payment_status:'unpaid'},
 {participant_id:2,user_id:2,status:'joined',display_name:'Maria Guest',role:'participant',total:30,payment_status:'paid',selection_confirmed_at:'2026-01-01'},
 {participant_id:3,user_id:3,status:'joined',display_name:'Dan Guest',role:'participant',total:20,payment_status:'unpaid'}
];
const data={participants:people,my_participant_id:2,currency:'RON',status:'open',expected_participants_count:3,can_close:false};
afterEach(()=>{cleanup();setLanguage('en')});
describe('mobile bill workflow',()=>{
 it('anchors eight seats in the table grid and highlights owner',()=>{
   const guests=Array.from({length:8},(_,i)=>({...people[i%3],participant_id:i+1,role:i===0?'owner':'participant'}));
   const {container}=render(<RoundTable participants={guests} myParticipantId={2} expectedCount={8}/>);
   const seats=[...container.querySelectorAll('.gather-table-scene .gather-table-position')];
   expect(seats).toHaveLength(8);
   expect(new Set(seats.map(s=>s.style.getPropertyValue('--seat-row')+s.style.getPropertyValue('--seat-col'))).size).toBe(8);
   expect(container.querySelector('.gather-table-person.is-owner')).toBeTruthy();
   expect(container.querySelector('.gather-table-person.is-me')).toBeTruthy();
 });
 it('uses a grid for larger groups without dropping participants',()=>{
   const participants=Array.from({length:20},(_,i)=>({...people[1],participant_id:i+1,display_name:'Guest '+i}));
   const {container}=render(<RoundTable participants={participants}/>);
   expect(container.querySelectorAll('.gather-table-grid .gather-table-person')).toHaveLength(20);
 });
 it('keeps six journey states and distinguishes report from receipt',()=>{
   const {container,rerender}=render(<BillTimeline data={data}/>);
   expect(container.querySelectorAll('.mobile-timeline-step')).toHaveLength(6);
   expect(journeyState(data).active).toBe(2);
   rerender(<BillTimeline data={{...data,status:'closed'}}/>);
   expect(container.querySelector('[aria-current="step"]').textContent).toContain('Payment reported');
   const reported=people.map(p=>p.role==='owner'?p:{...p,payment_status:'paid'});
   expect(journeyState({...data,status:'closed',participants:reported}).active).toBe(5);
   const received=reported.map(p=>p.role==='owner'?p:{...p,payment_status:'received'});
   expect(journeyState({...data,status:'closed',participants:received}).active).toBe(-1);
 });
 it('allows the owner to acknowledge reports only in People',()=>{
   const onAction=vi.fn(),onPeople=vi.fn();
   const props={data:{...data,status:'closed'},isOwner:true,busy:false,onAction,onPeople};
   const {rerender}=render(<ParticipantShareList {...props} mode="people"/>);
   fireEvent.click(screen.getByRole('button',{name:'Confirm received'}));
   expect(onAction).toHaveBeenCalledWith('confirm_receipt',{participant_id:2});
   onAction.mockClear();
   rerender(<ParticipantShareList {...props} mode="summary"/>);
   fireEvent.click(screen.getByRole('button',{name:'Confirm received'}));
   expect(onPeople).toHaveBeenCalledWith(2);
   expect(onAction).not.toHaveBeenCalled();
 });
 it('preserves item values, moves allocated items below unfinished ones and filters without mutation',()=>{
   const items=[{item_id:1,quantity:2,remaining_quantity:0,total_price:50},{item_id:2,quantity:3,remaining_quantity:1,total_price:30}];
   expect(filterUnassigned(items,false).map(i=>i.item_id)).toEqual([2,1]);
   expect(filterUnassigned(items,true)).toEqual([items[1]]);
   expect(items.map(i=>i.total_price)).toEqual([50,30]);
   expect(items.map(i=>i.item_id)).toEqual([1,2]);
 });
 it('offers completed item editing and a real filter switch',()=>{
   const onChange=vi.fn(),onEdit=vi.fn();
   const {container}=render(<><UnassignedSwitch checked={false} count={1} onChange={onChange}/><AllocationItemCard item={{item_id:1,name:'Pasta',total_price:50}} currency="RON" fullyAllocated firstCompleted><button onClick={onEdit}>Decrease quantity</button></AllocationItemCard></>);
   fireEvent.click(screen.getByRole('switch'));
   expect(onChange).toHaveBeenCalledWith(true);
   const details=container.querySelector('details');
   expect(details.open).toBe(false);
   expect(details.querySelector('.mobile-allocated-name').textContent).toBe('Pasta');
   details.open=true;
   fireEvent.click(within(details).getByRole('button',{name:'Decrease quantity'}));
   expect(onEdit).toHaveBeenCalledOnce();
 });
 it('localizes project labels and the new flow without translating names',()=>{
   setLanguage('ro');
   expect(t('My projects')).toBe('Proiectele mele');
   expect(t('No matching projects')).not.toBe('No matching projects');
   expect(t('Managed in Split Bill')).not.toBe('Managed in Split Bill');
   render(<ParticipantShareList data={data} isOwner={false} mode="summary"/>);
   expect(screen.getByText('Alex Owner')).toBeTruthy();
   expect(t('Completed items')).toBe('Produse repartizate');
 });
});
