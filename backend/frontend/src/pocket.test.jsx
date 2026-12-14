import React from 'react';
import {afterEach,describe,it,expect,vi} from 'vitest';
import {render,cleanup,screen,fireEvent,within} from '@testing-library/react';
import {ShareItem,Stamps} from './Pocket';
import {BillSummaryStrip} from './professional/CorePages';
import {setLanguage} from './i18n';

afterEach(()=>{cleanup();setLanguage('en')});

describe('Core mobile journeys',()=>{
  it('submits only the chosen participants and excludes anyone who has left',()=>{
    const apply=vi.fn();
    const people=['Ana','Ioana','Matei'].map((display_name,i)=>({display_name,participant_id:i+1}));
    const picker=rows=><ShareItem people={rows} onApply={apply} item={{name:'Pizza',total_price:40}} currency="RON"/>;
    const view=render(picker(people));
    const dialog=view.container.querySelector('dialog');
    dialog.showModal=()=>dialog.setAttribute('open','');
    dialog.close=()=>dialog.removeAttribute('open');
    fireEvent.click(screen.getByRole('button',{name:'Share item'}));
    fireEvent.click(within(dialog).getByRole('button',{name:'Ioana'}));
    view.rerender(picker(people.slice(0,2)));
    expect(within(dialog).getByText(/Split equally/).disabled).toBe(true);
    fireEvent.click(within(dialog).getByRole('button',{name:'Ioana'}));
    fireEvent.click(within(dialog).getByText(/Split equally/));
    expect(apply).toHaveBeenCalledExactlyOnceWith([1,2]);
  });
  it('measures allocation against the bill before tip, independently of settlement',()=>{
    render(<BillSummaryStrip data={{status:'open',bill_total:80,assigned_total:40,grand_total:88,remaining_total:40}} mine={{total:44}} currency="RON"/>);
    const bar=screen.getByRole('progressbar',{name:'Items allocated'});
    expect(bar.value/bar.max).toBe(.5);
    expect(screen.queryByText(/complete/i)).toBeNull();
  });
  it('keeps pending, missing and approved slots distinct without creating a voucher',()=>{
    const view=render(<Stamps target={3} approved={1} pending={1} review={false}/>);
    for(const name of ['Approved','Submitted','Missing'])expect(screen.getByRole('img',{name})).toBeTruthy();
    setLanguage('ro');
    view.rerender(<Stamps target={3} approved={1} pending={2} review/>);
    expect(screen.getAllByRole('img',{name:'În verificare'})).toHaveLength(2);
    expect(screen.queryByRole('button')).toBeNull();
  });
});
