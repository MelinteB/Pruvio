import test from 'node:test';
import assert from 'node:assert/strict';
import {normalizeVoucherCode,makeVoucherDecoder} from '../src/campaignQR.js';
test('validates the actual twelve-character one-time reward format',()=>{
 assert.equal(normalizeVoucherCode(' ab1234cdef90 '),'AB1234CDEF90');
 for(const bad of ['',null,'123456789012345678901234','https://pruvs.io/redeem/AB1234CDEF90','AB1234CDEFG0'])assert.equal(normalizeVoucherCode(bad),null);
});
test('native QR selects the reward rather than the first unrelated barcode',async()=>{
 const original=globalThis.BarcodeDetector;
 try{
  globalThis.BarcodeDetector=class {static async getSupportedFormats(){return ['qr_code']} async detect(){return [{rawValue:'unrelated'},{rawValue:'ab1234cdef90'}]}};
  const decode=await makeVoucherDecoder();
  assert.equal(await decode({},{}),'ab1234cdef90');
 }finally{if(original===undefined)delete globalThis.BarcodeDetector;else globalThis.BarcodeDetector=original}
});
test('software fallback tolerates browsers without native detector and empty frames',async()=>{
 const original=globalThis.BarcodeDetector;
 try{
  delete globalThis.BarcodeDetector;
  const decode=await makeVoucherDecoder();
  assert.equal(await decode({},{}),null);
  const canvas={getContext:()=>({drawImage(){},getImageData(){return {data:new Uint8ClampedArray(64*64*4).fill(255),width:64,height:64}}})};
  assert.equal(await decode({width:64,height:64},canvas),null);
 }finally{if(original!==undefined)globalThis.BarcodeDetector=original}
});
