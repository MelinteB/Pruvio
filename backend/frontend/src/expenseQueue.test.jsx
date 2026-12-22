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
