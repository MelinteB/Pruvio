import React from 'react';
import {it,vi,expect,afterEach} from 'vitest';
import {screen,render,fireEvent,cleanup} from '@testing-library/react';
import {request} from './api';
import ServiceWindow from './ServiceWindow';
vi.mock('./api',()=>({request:vi.fn()}));
vi.mock('./i18n',()=>({getLanguage:()=> 'en'}));
afterEach(()=>{cleanup();vi.resetAllMocks()});
it('loads only on demand and clears stale figures on failure',async()=>{
 const api={requests:10,successes:10,errors:0,refused:0,p95_ms:42};
 request.mockResolvedValueOnce({api,uploads:{...api,p95_ms:null},limit:4096,seconds:50})
   .mockRejectedValueOnce(new Error('private'));
 render(<ServiceWindow/>);
 expect(request).not.toHaveBeenCalled();
 fireEvent.click(screen.getByText('Check now'));
 await screen.findByText('42 ms');
 expect(request).toHaveBeenCalledWith('/admin/service-window');
 fireEvent.click(screen.getByText('Check now'));
 await screen.findByText('Service data unavailable.');
 expect(screen.queryByText('42 ms')).toBeNull();
 expect(screen.queryByText('private')).toBeNull();
});

it('reports the beta cohort without showing addresses',async()=>{
 const sample={requests:0,successes:0,errors:0,refused:0,p95_ms:null};
 request.mockResolvedValueOnce({api:sample,uploads:sample,seconds:0,limit:4096,
   enrollment:{mode:'invite',invited:12,limit:25}});
 render(<ServiceWindow/>);
 fireEvent.click(screen.getByText('Check now'));
 expect(await screen.findByText(/Invited addresses 12 \/ 25/)).toBeTruthy();
});
