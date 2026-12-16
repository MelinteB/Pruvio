import React from 'react';
import {it,expect,vi} from 'vitest';
import {render,screen,fireEvent,waitFor,cleanup} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import {request} from './api';
import Inbox from './Inbox';
vi.mock('./api',async importOriginal=>({...await importOriginal(),request:vi.fn()}));
it('refreshes the selected inbox page exactly once per tap',async()=>{
  request.mockResolvedValue({unread_count:0,rows:[],total:0});
  try{
    render(<MemoryRouter><Inbox/></MemoryRouter>);
    await waitFor(()=>expect(request).toHaveBeenCalledTimes(1));
    const refresh=screen.getByRole('button',{name:'Refresh status'});
    fireEvent.click(refresh);
    await waitFor(()=>expect(refresh.disabled).toBe(false));
    expect(request).toHaveBeenCalledTimes(2);
    expect(request.mock.calls[1]).toEqual(request.mock.calls[0]);
  }finally{cleanup();}
});
