import React from 'react';
import {it,expect,vi} from 'vitest';
import {render} from '@testing-library/react';
import AdminReceiptLocation from './AdminReceiptLocation';
vi.mock('./i18n',()=>({getLanguage:()=>'en',t:s=>s}));

it('displays zero and negative coordinates and distinguishes missing and edited data',()=>{
  const {container,rerender,unmount}=render(<AdminReceiptLocation row={{}}/>);
  expect(container.textContent).toContain('Location not shared');
  rerender(<AdminReceiptLocation row={{latitude:0,longitude:-73.02,location_source:'manual'}}/>);
  expect(container.textContent).toContain('Latitude 0.000000');
  expect(container.textContent).toContain('Longitude -73.020000');
  expect(container.textContent).toContain('Manually edited');
  unmount();
});

it('omits coordinates by default and sends only the selected point when enabled',async()=>{
  const {uploadFile}=await import('./api');
  const sent=[];
  class Upload {
    upload={};
    open(){}
    setRequestHeader(){}
    send(form){sent.push(form);this.status=200;this.responseText='{}';this.onload()}
  }
  vi.stubGlobal('XMLHttpRequest',Upload);
  try{
    const file=new File(['sample'],'receipt.jpg',{type:'image/jpeg'});
    await uploadFile(file,()=>{});
    expect(sent[0].has('admin_location')).toBe(false);
    const adminLocation={latitude:0,longitude:10,source:'manual'};
    await uploadFile(file,()=>{},null,{adminLocation,review:{total:1}});
    expect(JSON.parse(sent[1].get('admin_location'))).toEqual(adminLocation);
    expect(sent[1].has('review')).toBe(true);
  }finally{vi.unstubAllGlobals()}
});

it('accepts Romanian coordinates and hides correction controls without permission',async()=>{
  const {fireEvent}=await import('@testing-library/react');
  const onAssign=vi.fn(),row={id:7,module:'split_bill'};
  const ui=render(<AdminReceiptLocation row={row} onAssign={onAssign}/>);
  fireEvent.click(ui.getByText('Add location'));
  const save=ui.getByText('Save location');
  expect(save.disabled).toBe(true);
  fireEvent.change(ui.getByLabelText('Latitude'),{target:{value:'91'}});
  fireEvent.change(ui.getByLabelText('Longitude'),{target:{value:'-26,1'}});
  expect(save.disabled).toBe(true);
  fireEvent.change(ui.getByLabelText('Latitude'),{target:{value:'0'}});
  fireEvent.click(save);
  expect(onAssign).toHaveBeenCalledWith(7,{latitude:0,longitude:-26.1});
  fireEvent.click(ui.getByText('Cancel'));
  ui.rerender(<AdminReceiptLocation row={{...row,latitude:0,longitude:-26.1,location_source:'admin'}} onAssign={onAssign}/>);
  expect(ui.getByText(/Added later by an admin/)).toBeTruthy();
  expect(ui.queryByRole('button')).toBeNull();
  ui.unmount();
});

it.each(['device','manual','admin'])('prefills %s coordinates and submits a guarded correction',async source=>{
  const {fireEvent}=await import('@testing-library/react');
  const onAssign=vi.fn();
  const row={id:8,module:'split_bill',can_correct_location:true,latitude:0,longitude:11,location_source:source};
  const ui=render(<AdminReceiptLocation row={row} onAssign={onAssign}/>);
  fireEvent.click(ui.getByText('Edit location'));
  expect(ui.getByLabelText('Latitude').value).toBe('0.000000');
  const save=ui.getByText('Save location');
  expect(save.disabled).toBe(true);
  fireEvent.change(ui.getByLabelText('Longitude'),{target:{value:'181'}});
  expect(save.disabled).toBe(true);
  fireEvent.change(ui.getByLabelText('Longitude'),{target:{value:'26,1025'}});
  fireEvent.click(save);
  expect(onAssign).toHaveBeenCalledWith(8,{latitude:0,longitude:26.1025,previous:{latitude:0,longitude:11,source}});
  ui.unmount();
});
