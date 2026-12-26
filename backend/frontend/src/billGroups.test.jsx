import React from 'react';
import {afterEach,it,expect} from 'vitest';
import {render,screen,cleanup,fireEvent} from '@testing-library/react';
import {groupLines,applyQuantity} from './billGroups';
import {participantColors} from './participant-colors';
import {GroupBreakdown,AllocationItemCard,allocationGroups} from './professional/BillMobileFlow';

afterEach(cleanup);
const me={participant_id:7,assigned_to:'Bogdan',quantity:1,amount:10};
const friend={participant_id:8,assigned_to:'Ioana',quantity:1,amount:10};
const row=(id,person,extra={})=>({item_id:id,name:'Coffee',quantity:1,unit_price:10,total_price:10,currency:'RON',
  remaining_quantity:person?0:1,assignments:person?[person]:[],...extra});
it('groups identical names and numeric prices and sums original line totals without rounding away discounts',()=>{
  const data=[row(1,me),row(2,me,{name:' COFFEE ',unit_price:'10.00',total_price:9}),row(3,null,{unit_price:12}),row(4,null,{currency:'EUR'}),row(5,null,{name:'Tea'})];
  const grouped=groupLines(data);
  expect(grouped).toHaveLength(4);
  expect(grouped[0]).toMatchObject({quantity:2,total_price:19,assignments:[{participant_id:7,quantity:2}]});
  expect(data[0].assignments[0].quantity).toBe(1);
  expect(grouped[0].lines.map(i=>i.item_id)).toEqual([1,2]);
});
it('puts unassigned rows before my completed items and shared items',()=>{
  const data=[row(1,null,{name:'Tea'}),row(2,friend),row(3,me,{name:'Cake'}),row(4,me)];
  expect(allocationGroups(data,7,false,false,false).map(g=>g.item.item_id)).toEqual([1,3,2]);
  expect(allocationGroups(data,7,true,false,false).map(g=>g.item.item_id)).toEqual([1]);
});
it('edits original quantities in order, preserves other claims, and supports half units',()=>{
  const [g]=groupLines([row(1,friend),row(2,null),row(3,me),row(4,null)]);
  const q={1:0,2:0,3:1,4:0,99:2};
  applyQuantity(q,g,1.5);
  expect(q).toEqual({1:0,2:.5,3:1,4:0,99:2});
  applyQuantity(q,g,0);
  expect(q).toEqual({1:0,2:0,3:0,4:0,99:2});
  expect(g.lines[0].assignments[0]).toEqual(friend);
});
it('does not pool missing prices or edit locked shares',()=>{
  expect(groupLines([row(1,null,{unit_price:null}),row(2,null,{unit_price:null})])).toHaveLength(2);
  const [g]=groupLines([row(1,me,{shared_item:true}),row(2,null)]);
  const q={1:1,2:0};
  applyQuantity(q,g,2);
  expect(q).toEqual({1:1,2:0});
});
it('displays initials and shows the full name on focus, hover and tap without expanding',()=>{
  const [item]=groupLines([row(1,me),row(2,friend)]);
  const {container}=render(<AllocationItemCard item={item} currency="RON" fullyAllocated colors={participantColors([me,friend])}>Edit</AllocationItemCard>);
  const button=screen.getByRole('button',{name:/Bogdan/});
  expect(button.textContent).toBe('B');
  expect(container.textContent).not.toContain('Bogdan');
  fireEvent.focus(button);
  expect(screen.getByRole('tooltip').textContent).toContain('Bogdan');
  fireEvent.keyDown(button,{key:'Escape'});
  expect(screen.queryByRole('tooltip')).toBeNull();
  fireEvent.pointerEnter(button,{pointerType:'mouse'});
  expect(screen.getByRole('tooltip').textContent).toContain('Bogdan');
  fireEvent.pointerLeave(button);
  fireEvent.click(button);
  expect(screen.getByRole('tooltip').textContent).toContain('Bogdan');
  expect(container.querySelector('details').open).toBe(false);
});
it('puts untouched rows before partially allocated groups, then completed rows',()=>{
  const data=[row(1,me,{name:'Cake'}),row(2,friend),row(3,null),row(4,null,{name:'Tea'}),
    row(5,friend,{name:'Juice'}),row(6,me,{name:'Water',quantity:2,remaining_quantity:1})];
  const result=allocationGroups(data,7,false,false,true);
  expect(result.map(r=>r.item.item_id)).toEqual([4,2,6,1,5]);
  expect(result[0].heading).toBe('De împărțit');
  expect(result[1].item.remaining_quantity).toBe(1);
  expect(result[1].item.lines).toHaveLength(2);
  expect(allocationGroups(data,7,true,false,false).map(r=>r.item.item_id)).toEqual([3,4,6]);
  expect(allocationGroups(data,7,true,true,false).map(r=>r.item.item_id)).toEqual([1,2,4,5,6]);
});
it('moves a row back to the top when a participant releases their unit',()=>{
  const data=[row(1,me),row(2,friend,{name:'Tea'})];
  const order=()=>allocationGroups(data,7,false,false,false).map(r=>r.item.item_id);
  expect(order()).toEqual([1,2]);
  data[1]=row(2,null,{name:'Tea'});
  expect(order()).toEqual([2,1]);
});
it('keeps individual controls behind an icon without a separate receipt count row',()=>{
  const lines=()=><span>Individual items</span>;
  const {container,rerender}=render(<GroupBreakdown name="Tea" complete={false} render={lines}/>);
  expect(container.textContent).toBe('');
  fireEvent.click(screen.getByRole('button',{name:/Tea/}));
  expect(container.textContent).toBe('Individual items');
  rerender(<GroupBreakdown name="Tea" complete render={lines}/>);
  expect(screen.queryByRole('button')).toBeNull();
  expect(container.textContent).toBe('Individual items');
});
