import React from 'react';
import {afterEach,it,expect,vi} from 'vitest';
import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import BillContacts from './BillContacts';
import {setLanguage} from './i18n';
import {copy} from './api';

vi.mock('./api',()=>({money:(v,c)=>v+' '+c,copy:vi.fn()}));
afterEach(()=>{cleanup();vi.resetAllMocks();setLanguage('en')});

const me={participant_id:1,display_name:'Ana',role:'owner',total:774};
const other={participant_id:2,display_name:'Matei',total:0};
const data={my_participant_id:1,participants:[me],status:'open',currency:'RON',joined_participants_count:1,expected_participants_count:2};
const link='https://pruvs.io/bill/test';
function open(overrides={},props={}){
  render(<BillContacts data={{...data,...overrides}} link={link} {...props}/>);
  fireEvent.click(document.querySelector('summary'));
}
it('offers the existing invite dialog for a solo owner with space',()=>{
  const onInvite=vi.fn();
  open({},{onInvite});
  expect(screen.getByText(/No one else/)).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:'Invite more'}));
  expect(onInvite).toHaveBeenCalledOnce();
});
it('offers a seat adjustment when the only seat is occupied',()=>{
  const onIncrease=vi.fn();
  open({expected_participants_count:1},{onIncrease});
  fireEvent.click(screen.getByRole('button',{name:'Increase people count'}));
  expect(onIncrease).toHaveBeenCalledOnce();
});
it('explains an empty closed bill without inviting',()=>{
  open({status:'closed'},{onInvite:vi.fn()});
  expect(screen.getByText(/no other participants/i)).toBeTruthy();
  expect(screen.queryByRole('button')).toBeNull();
});
it('excludes self, preserves the international SMS prefix and prepares an unsent message',()=>{
  open({participants:[me,{...other,phone_number:'+40 700 000 000'}]});
  expect(screen.queryByText('Ana')).toBeNull();
  const sms=screen.getByRole('link',{name:'SMS'});
  expect(sms.href).toContain('sms:+40700000000');
  expect(decodeURIComponent(sms.href)).toContain(link);
  expect(screen.getByRole('link',{name:'WhatsApp'}).href).toContain('wa.me/40700000000?');
});
it('offers a recipient chooser and localized clipboard fallback when the phone is private',async()=>{
  setLanguage('ro');copy.mockRejectedValue(new Error('Denied'));
  open({participants:[me,other]});
  expect(screen.queryByText('SMS')).toBeNull();
  expect(screen.getByRole('link',{name:'WhatsApp'}).href).toContain('wa.me/?text=');
  fireEvent.click(screen.getByRole('button',{name:'Copiază mesajul'}));
  expect((await screen.findByRole('textbox')).value).toContain('Salut Matei!');
});
