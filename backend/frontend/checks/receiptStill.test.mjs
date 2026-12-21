import {test} from 'vitest';
import assert from 'node:assert/strict';
import {receiptStill,priceFocus} from '../src/receiptFrame.mjs';

test('use a larger still, fall back on orientation, size, or unsupported devices',async()=>{
  const photo={type:'image/jpeg',size:5000000};
  class Camera {async takePhoto(){return photo}}
  const take=(width,height)=>receiptStill({},1080,1920,Camera,async()=>({width,height}));
  assert.equal(await take(3000,4000),photo);
  assert.equal(await take(4000,3000),null);
  assert.equal(await take(720,1280),null);
  assert.equal(await receiptStill({},1080,1920,null),null);
  photo.size=11000000;
  assert.equal(await take(3000,4000),null);
});

test('one blank area is tolerated, two soft areas prompt a retake',()=>{
  const testZones=blank=>priceFocus([[.1,.05],[.9,.05],[.9,.95],[.1,.95]],1200,2400,(x,y,width,height)=>{
    assert.ok(x>600 && x+width<1200 && y>0 && y+height<2400);
    const data=new Uint8ClampedArray(width*height*4);
    if(blank--<=0)for(let i=0;i<data.length;i+=16)data[i+1]=200;
    return {width,height,data};
  });
  assert.equal(testZones(1),true);
  assert.equal(testZones(2),false);
});
