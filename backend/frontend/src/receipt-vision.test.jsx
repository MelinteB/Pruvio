import React from 'react';
import {it,expect,vi} from 'vitest';
import {screen,render,fireEvent,cleanup} from '@testing-library/react';
import ReceiptReview from './ReceiptReview';
vi.mock('./i18n',()=>({getLanguage:()=>'en'}));
vi.mock('./ReceiptPhoto',()=>({default:()=>null}));
vi.mock('./api',()=>({money:n=>String(n)}));

it('keeps Azure available and submits suggested rows only on explicit save',()=>{
  const submit=vi.fn();
  const draft={token:'proof',currency:'RON',total:23.98,
    azure_items:[{name:'Merged row',quantity:1,unit_price:4.99,total_price:18.99}],
    items:[{name:'Mozzarella',quantity:1,unit_price:18.99,total_price:18.99,verify:true},
           {name:'Budinca',quantity:1,unit_price:4.99,total_price:4.99,verify:false}]};
  render(<ReceiptReview draft={draft} submit={submit}/>);
  fireEvent.click(screen.getByText(/Compare with Azure/));
  expect(screen.getByText(/Merged row/)).toBeTruthy();
  expect(screen.getAllByText('Check against photo')).toHaveLength(1);
  expect(submit).not.toHaveBeenCalled();
  fireEvent.click(screen.getByText('Save reviewed receipt'));
  expect(submit).toHaveBeenCalledWith({token:'proof',items:[
    {name:'Mozzarella',quantity:'1',unit_price:'18.99'},
    {name:'Budinca',quantity:'1',unit_price:'4.99'}]});
  cleanup();
});
