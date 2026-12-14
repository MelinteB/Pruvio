import React from 'react';
import {afterEach,it,expect,vi} from 'vitest';
import {render,cleanup,screen,fireEvent} from '@testing-library/react';
import {ChatAlert} from './professional/ProjectChatAlerts';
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
