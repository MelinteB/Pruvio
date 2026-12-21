import {test} from 'vitest';
import assert from 'node:assert/strict';
import {receiptFrame,receiptFocus,softText,paperAngle,unevenLight} from '../src/receiptFrame.mjs';

function image(left=20,top=10,bottom=110,light=220){
  const data=new Uint8ClampedArray(100*120*4);
  for(let y=0;y<120;y++)for(let x=0;x<100;x++){
    const i=4*(100*y+x);
    data.fill(x>=left&&x<=75&&y>=top&&y<=bottom?light:40,i,i+3);
  }
  return {data,width:100,height:120};
}
test('outline, stability, distance and lighting',()=>{
  const {corners,hint}=receiptFrame(image());
  assert.equal(hint,'steady');
  assert.equal(receiptFrame(image(),corners).hint,'ready');
  assert.equal(receiptFrame(image(0)).hint,'back');
  assert.equal(receiptFrame(image(25,35,80)).hint,'closer');
  assert.equal(receiptFrame(image(20,10,110,60)).hint,'dark');
  assert.equal(softText(image(0,0,119,40)),true);
  assert.equal(softText(image()),false);
});
test('focus follows shifted paper without hunting',async()=>{
  const calls=[];
  const focus=receiptFocus({getCapabilities:()=>({focusMode:['continuous']}),applyConstraints:async c=>calls.push(c.advanced[0])});
  await focus(receiptFrame(image()).corners,0);
  await focus(receiptFrame(image()).corners,1500);
  await focus(receiptFrame(image(40)).corners,2000);
  assert.equal(calls.length,2);
  assert.equal(calls[0].focusMode,'continuous');
  assert.equal(calls[0].pointsOfInterest[0].x,.475);
  assert.ok(calls[1].pointsOfInterest[0].x>.55);
});
test('unsupported focus does not interrupt preview',async()=>{
  const focus=receiptFocus({applyConstraints:async()=>{throw Error()}});
  await focus(receiptFrame(image()).corners,0);
});
test('perspective and uneven lighting',()=>{
  assert.equal(paperAngle([[.3,.1],[.7,.1],[.9,.9],[.1,.9]]),true);
  assert.equal(paperAngle(receiptFrame(image()).corners),false);
  const clipped=image(0,0,119,255);
  assert.equal(unevenLight(clipped),false);
  clipped.data.fill(145,0,clipped.data.length/3);
  assert.equal(unevenLight(clipped),true);
});
