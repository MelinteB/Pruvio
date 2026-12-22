import React,{useContext} from 'react';
import {it,expect,vi,afterEach} from 'vitest';
import {cleanup,render,screen,fireEvent,waitFor} from '@testing-library/react';
import {MemoryRouter} from 'react-router-dom';
import {request,send} from './api';
import PdfQueue,{PdfContext} from './PdfQueue';
vi.mock('./api',()=>({headers:()=>({}),request:vi.fn(),send:vi.fn()}));
vi.mock('./i18n',()=>({getLanguage:()=>'ro'}));
afterEach(()=>{cleanup();vi.clearAllMocks();sessionStorage.clear()});
function Example(){
 const q=useContext(PdfContext);
 return <button disabled={q.busy} onClick={()=>q.start({id:9},true)}>PDF</button>
}
it('blocks repeat requests across navigation and unlocks when ready',async()=>{
 const pending={id:'a',report_id:9,state:'queued',scans:true,lang:'ro'};
 request.mockResolvedValue(null);
 send.mockImplementation(async()=>{request.mockResolvedValue(pending);return pending});
 render(<MemoryRouter><PdfQueue uid={1}><Example/></PdfQueue></MemoryRouter>);
 const b=screen.getByText('PDF');
 fireEvent.click(b);fireEvent.click(b);
 await screen.findByText(/Pregătim PDF-ul/);
 expect(send).toHaveBeenCalledTimes(1);expect(b.disabled).toBe(true);
 request.mockResolvedValue({...pending,state:'ready'});
 window.dispatchEvent(new Event('focus'));
 await waitFor(()=>expect(b.disabled).toBe(false));
 expect(screen.getByText('Descarcă PDF')).toBeTruthy();
});

it('remembers close across reloads and PDF links, scoped to user and job',async()=>{
 const mount=uid=>render(<MemoryRouter initialEntries={['/expenses/9?pdf=a']}><PdfQueue uid={uid}><Example/></PdfQueue></MemoryRouter>);
 const job={id:'a',report_id:9,state:'ready'};
 request.mockResolvedValue(job);
 const first=mount(17);
 fireEvent.click(await screen.findByLabelText('Închide'));
 expect(screen.queryByRole('status')).toBeNull();
 first.unmount();
 const again=mount(17);
 await waitFor(()=>expect(request.mock.calls.length).toBeGreaterThan(1));
 expect(screen.queryByRole('status')).toBeNull();
 again.unmount();
 const other=mount(18);
 expect(await screen.findByText('Descarcă PDF')).toBeTruthy();
 other.unmount();
 request.mockResolvedValue({...job,id:'b'});
 mount(17);
 expect(await screen.findByText('Descarcă PDF')).toBeTruthy();
 localStorage.removeItem('pruvs:pdf-dismissed:17');
});
