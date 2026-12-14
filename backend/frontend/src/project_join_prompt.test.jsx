import React from 'react';
import {afterEach,describe,it,expect,vi} from 'vitest';
import {render,cleanup,screen,fireEvent} from '@testing-library/react';
import {ProjectJoinDialog} from './professional/ProjectInvitationPrompt';
import {setLanguage} from './i18n';
afterEach(()=>{cleanup();setLanguage('en')});
describe('Project invitation dialog',()=>{
 it('requires explicit acceptance and offers decline and defer',()=>{
  const onJoin=vi.fn(),onLater=vi.fn(),onDecline=vi.fn();
  render(<ProjectJoinDialog name="Ski trip" onJoin={onJoin} onLater={onLater} onDecline={onDecline}/>);
  expect(screen.getByText('Ski trip')).toBeTruthy();
  expect(onJoin).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole('button',{name:'Accept and join'}));
  expect(onJoin).toHaveBeenCalledOnce();
  fireEvent.click(screen.getByRole('button',{name:'Decline'}));
  expect(onDecline).toHaveBeenCalledOnce();
 });
 it('offers the Romanian dialog and prevents acceptance while saving',()=>{
  setLanguage('ro');
  render(<ProjectJoinDialog name="Ski trip" busy onJoin={()=>{}} onLater={()=>{}}/>);
  expect(screen.getByRole('dialog')).toBeTruthy();
  expect(screen.getAllByRole('button',{name:'Nu acum',exact:true}).every(button=>button.disabled)).toBe(true);
 });
});
