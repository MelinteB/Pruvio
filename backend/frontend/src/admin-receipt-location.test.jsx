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
