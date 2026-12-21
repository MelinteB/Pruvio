import test from 'node:test';
import assert from 'node:assert/strict';
import {receiptFile,saveReceipt} from '../src/receiptDownload.mjs';

const blob=new Blob(['original'],{type:'image/jpeg'});
const file=receiptFile(blob,'../bill.png',1);
test('preserves file bytes and uses content type',()=>{
  assert.equal(file.filename,'bill.jpg');
  assert.equal(file.blob,blob);
  assert.equal(receiptFile(new Blob(['login'],{type:'text/html'}),'x.jpg',2),null);
  assert.equal(receiptFile(new Blob([]),'x.jpg',2),null);
  assert.equal(receiptFile(new Blob(['pdf']),'x.pdf',2).type,'application/pdf');
});
test('web starts a real download',async t=>{
  const anchor={click(){assert.equal(this.download,'bill.jpg');assert.match(this.href,/^blob:/)},remove(){}};
  globalThis.document={createElement:()=>anchor,body:{append(){}}};
  t.mock.method(globalThis,'setTimeout',fn=>fn());
  assert.equal(await saveReceipt(file),'started');
  delete globalThis.document;
});
test('Android distinguishes success, cancellation and errors',async()=>{
  globalThis.FileReader=class {
    async readAsDataURL(blob){
      this.result='data:image/jpeg;base64,'+Buffer.from(await blob.arrayBuffer()).toString('base64');
      this.onload();
    }
  };
  for(const saved of [true,false]){
    globalThis.pruvsReceiptSaver={save:async payload=>{
      assert.equal(Buffer.from(payload.data,'base64').toString(),'original');
      assert.equal(payload.filename,'bill.jpg');
      return {saved};
    }};
    assert.equal(await saveReceipt(file),saved?'saved':'cancelled');
  }
  globalThis.pruvsReceiptSaver={save:async()=>{throw Error('Storage full')}};
  await assert.rejects(saveReceipt(file),/Storage full/);
  delete globalThis.pruvsReceiptSaver;
  delete globalThis.FileReader;
});
