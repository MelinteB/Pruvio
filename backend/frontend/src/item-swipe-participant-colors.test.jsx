import React from 'react';
import {afterEach,describe,expect,it,vi} from 'vitest';
import {act,cleanup,fireEvent,render,screen} from '@testing-library/react';
import {allocationStrike,itemShareGradient,itemSharePreviewGradient,participantColors} from './participant-colors';
import ItemSwipeGesture from './ItemSwipeGesture';

afterEach(()=>{cleanup();vi.useRealTimers()});

const colors=participantColors([
  {participant_id:1,display_name:'Owner'},
  {participant_id:2,display_name:'Guest'}
]);
const item={
  item_id:5,name:'Coffee',quantity:4,
  assignments:[{participant_id:2,quantity:1,assignment_id:101}]
};

describe('Pruvs item gesture participant-color continuity',()=>{
  it('previews the selecting participant color without losing another participant color',()=>{
    const before=itemShareGradient(item,colors);
    const preview=itemSharePreviewGradient(item,colors,1,2);
    expect(before).toContain(colors['2'].soft);
    expect(preview).toContain(colors['1'].soft);
    expect(preview).toContain(colors['2'].soft);
    expect(preview).toContain('25.00%');
    expect(item.assignments).toHaveLength(1);
    expect(item.assignments[0].quantity).toBe(1);
  });

  it('removing the current participant selection keeps other participant colors',()=>{
    const allocated={...item,assignments:[
      {participant_id:1,quantity:2},
      {participant_id:2,quantity:1}
    ]};
    const preview=itemSharePreviewGradient(allocated,colors,1,0);
    expect(preview).toContain(colors['2'].soft);
    expect(preview).not.toContain(colors['1'].soft);
    expect(itemSharePreviewGradient(allocated,colors,1,2)).toContain(colors['1'].soft);
  });

  it('live swipe preview uses participant colors rather than a green overlay',()=>{
    const onSelect=vi.fn();
    const {container}=render(<ItemSwipeGesture
      item={item} own={0} max={3} step={1} disabled={false}
      participantId={1} colors={colors} className="item"
      onSelect={onSelect} style={{'--item-share-background':itemShareGradient(item,colors)}}>
       <button type="button">Add</button>
    </ItemSwipeGesture>);
    const card=container.querySelector('.pruvs-v7151-swipe-card');
    vi.spyOn(card,'getBoundingClientRect').mockReturnValue({
      left:0,right:300,top:0,bottom:100,width:300,height:100
    });
    fireEvent.pointerDown(card,{pointerId:1,button:0,clientX:10,clientY:20});
    fireEvent.pointerMove(card,{pointerId:1,clientX:210,clientY:20});
    const gradient=card.style.getPropertyValue('--item-share-background');
    expect(gradient).toContain(colors['1'].soft);
    expect(gradient).toContain(colors['2'].soft);
    expect(container.querySelector('.pruvs-v7151-gesture-progress')).toBeNull();
    expect(screen.queryByRole('button',{name:'Half'})).toBeNull();
    expect(screen.queryByRole('button',{name:'All'})).toBeNull();
    fireEvent.pointerUp(card,{pointerId:1,clientX:210,clientY:20});
    expect(onSelect).toHaveBeenCalledWith(2);
    expect(card.style.getPropertyValue('--item-share-background')).toContain(colors['2'].soft);
  });
});

function gesture(own=0,max=3){
  vi.useFakeTimers();
  const select=vi.fn();
  const view=render(<ItemSwipeGesture item={item} own={own} max={max} step={1} participantId={1}
    colors={colors} className="item" onSelect={select}><button>+</button></ItemSwipeGesture>);
  const card=view.container.firstChild;
  const point=(x,y=20)=>({pointerId:1,button:0,clientX:x,clientY:y});
  const down=()=>fireEvent.pointerDown(card,point(150));
  const move=(x,y)=>fireEvent.pointerMove(card,point(x,y));
  const up=()=>fireEvent.pointerUp(card,point(150));
  return {down,move,up,tap:()=>{down();up()},select,card,view};
}
it('selects one on tap and alternates half and one without a second write',()=>{
  for(const [own,taps,expected] of [[0,1,1],[0,2,.5],[1,2,.5],[.5,2,1],[0,1,.5]]){
    const g=gesture(own,expected===.5&&taps===1 ? .5 : 3);
    for(let i=0;i<taps;i++)g.tap();
    act(()=>vi.advanceTimersByTime(400));
    expect(g.select.mock.calls).toEqual([[expected]]);
    g.view.unmount();
  }
});
it('changes relative to the starting quantity and clears on a left swipe',()=>{
  for(const [own,x,next] of [[0,180,1],[2,120,1],[1,120,0],[.5,120,0],[2,420,3]]){
    const g=gesture(own);
    g.down();g.move(x);g.up();
    expect(g.select.mock.calls).toEqual([[next]]);
    g.view.unmount();
  }
});
it('previews progressive hold and saves only on release',()=>{
  const g=gesture(0,2.5);
  g.down();
  act(()=>vi.advanceTimersByTime(450));
  expect(g.card.textContent).toContain('1 of 2.5');
  act(()=>vi.advanceTimersByTime(1200));
  expect(g.select).not.toHaveBeenCalled();
  g.up();
  expect(g.select.mock.calls).toEqual([[2.5]]);
});
it('cancels scrolling, interrupted holds, and pending taps on unmount',()=>{
  const g=gesture();
  g.down();g.move(152,70);g.up();g.down();fireEvent.pointerCancel(g.card);
  g.tap();g.view.unmount();
  act(()=>vi.advanceTimersByTime(1200));
  expect(g.select).not.toHaveBeenCalled();
});
it('uses distinct participant strokes in proportion to assigned units',()=>{
  const line=allocationStrike({...item,assignments:[...item.assignments,{participant_id:1,quantity:3}]},colors);
  expect(line).toContain(colors[2].edge+' 0.00% 25.00%');
  expect(line).toContain(colors[1].edge+' 25.00% 100.00%');
  const group=participantColors(Array.from({length:15},(_,participant_id)=>({participant_id})));
  expect(new Set(Object.values(group).map(c=>c.edge)).size).toBe(15);
});

it('cancels a pending tap if a live update reduces availability',()=>{
  const g=gesture();
  g.tap();
  g.view.rerender(<ItemSwipeGesture item={item} own={0} max={0} step={1} participantId={1}
    colors={colors} className="item" onSelect={g.select}/>);
  act(()=>vi.advanceTimersByTime(450));
  expect(g.select).not.toHaveBeenCalled();
});
