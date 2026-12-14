import React from 'react';
import {afterEach, describe, expect, it, vi} from 'vitest';
import {cleanup, render, screen, fireEvent} from '@testing-library/react';
import RoundTable, {BillJourneySummary} from './professional/RoundTable';
import {setLanguage, t} from './i18n';

const people=[
 {participant_id:1,display_name:'Alex Owner',role:'owner',total:50,payment_status:'unpaid'},
 {participant_id:2,display_name:'Maria Guest',role:'participant',total:30,payment_status:'paid',selection_confirmed_at:'2026-01-01'},
 {participant_id:3,display_name:'Dan Guest',role:'participant',total:20,payment_status:'unpaid'}
];
const data={participants:people,my_participant_id:2,currency:'RON',status:'open',expected_participants_count:3,can_close:false};
afterEach(()=>{cleanup();setLanguage('en')});
describe('table journey',()=>{
 it('places each seat inside the scene and highlights owner',()=>{
   const {container}=render(<RoundTable participants={people} myParticipantId={2} expectedCount={3}/>);
   expect(container.querySelectorAll('.pruvs-table-scene .pruvs-table-position')).toHaveLength(3);
   expect(container.querySelector('.pruvs-table-person.is-owner').textContent).toContain('Alex Owner');
   expect(container.querySelector('.pruvs-table-person.is-me').textContent).toContain('Maria Guest');
 });
 it('uses a grid for larger groups without dropping participants',()=>{
   const participants=Array.from({length:20},(_,i)=>({...people[1],participant_id:i+1,display_name:'Guest '+i}));
   const {container}=render(<RoundTable participants={participants}/>);
   expect(container.querySelectorAll('.pruvs-table-grid .pruvs-table-person')).toHaveLength(20);
 });
 it('distinguishes selecting, reporting and owner confirmation',()=>{
   const onItems=vi.fn();
   const {rerender}=render(<BillJourneySummary data={data} isOwner={false} onItems={onItems}/>);
   expect(screen.getByText('Select and confirm items')).toBeTruthy();
   expect(screen.getByText('Selection confirmed')).toBeTruthy();
   fireEvent.click(screen.getByText('Review items'));
   expect(onItems).toHaveBeenCalledOnce();
   rerender(<BillJourneySummary data={{...data,status:'closed'}} isOwner={false} onItems={onItems}/>);
   expect(screen.getByText('Waiting for owner confirmation')).toBeTruthy();
   expect(screen.getByText('Pay and report payment')).toBeTruthy();
 });
 it('localizes project labels and summary without translating names',()=>{
   setLanguage('ro');
   expect(t('My projects')).toBe('Proiectele mele');
   expect(t('No matching projects')).not.toBe('No matching projects');
   expect(t('Managed in Split Bill')).not.toBe('Managed in Split Bill');
   render(<BillJourneySummary data={data} isOwner={false}/>);
   expect(screen.getByText('Parcursul notei')).toBeTruthy();
   expect(screen.getByText('Alex Owner')).toBeTruthy();
 });
});
