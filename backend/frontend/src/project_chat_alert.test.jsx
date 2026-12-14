import React from 'react';
import {afterEach,it,expect,vi} from 'vitest';
import {render,cleanup,screen,fireEvent} from '@testing-library/react';
import {ChatAlert,isAlertDestination} from './professional/ProjectChatAlerts';
afterEach(cleanup);
it('opens or dismisses a new chat notification using separate actions',()=>{
 const onOpen=vi.fn(),onClose=vi.fn();
 render(<ChatAlert alert={{title:'New message · Trip',body:'Alex sent a message'}} onOpen={onOpen} onClose={onClose}/>);
 fireEvent.click(screen.getByRole('button',{name:'Close notification'}));
 expect(onClose).toHaveBeenCalledOnce();
 expect(onOpen).not.toHaveBeenCalled();
 fireEvent.click(screen.getByRole('button',{name:'Open project chat'}));
 expect(onOpen).toHaveBeenCalledOnce();
});

it('renders a dismissible payment reminder with a safe bill deep link',()=>{
 const onOpen=vi.fn(),onClose=vi.fn();
 const alert={kind:'reminder',title:'Payment reminder',body:'Your share: 45 RON',url:'/bill/example?view=people&payment=1'};
 expect(isAlertDestination(alert)).toBe(true);
 expect(isAlertDestination({...alert,url:'https://evil.example'})).toBe(false);
 render(<ChatAlert alert={alert} onOpen={onOpen} onClose={onClose}/>);
 fireEvent.click(screen.getByRole('button',{name:'Open payment options'}));
 expect(onOpen).toHaveBeenCalledOnce();
 fireEvent.click(screen.getByRole('button',{name:'Close notification'}));
 expect(onClose).toHaveBeenCalledOnce();
});
