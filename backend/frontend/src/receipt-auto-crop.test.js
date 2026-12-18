import {it,expect,vi,afterEach} from 'vitest';
import {receiptBounds,cropReceipt} from './receiptAutoCrop.mjs';
function sample({w=200,h=300,background=55,paper=222,text=true,tilt=0,second=false}={}){
 const data=new Uint8ClampedArray(w*h*4);
 for(let y=0;y<h;y++)for(let x=0;x<w;x++){
   const j=4*(y*w+x);
   const u=x-Math.round(tilt*(y-150));
   const inside=y>=25&&y<275&&u>=45&&u<155;
   const ink=text&&y%11<2&&u%6<2&&u>55&&u<145;
   const value=inside?(ink?30:paper):(second&&x<40?paper:background);
   data.set([value,value,value,255],j);
 }
 return data;
}
afterEach(()=>vi.unstubAllGlobals());
it('keeps margins including the header and total on tilted paper',()=>{
 for(const tilt of [0,.04,-.04]){
  const box=receiptBounds(sample({tilt}),200,300);
  expect(box.x*200).toBeLessThan(45-125*Math.abs(tilt));
  expect((box.x+box.w)*200).toBeGreaterThan(155+125*Math.abs(tilt));
  expect(box.y*300).toBeLessThan(25);
  expect((box.y+box.h)*300).toBeGreaterThan(275);
  expect(box.w).toBeLessThan(.8);
 }
});
it('leaves uncertain, blank, transparent or competing objects alone',()=>{
 for(const opts of [{text:false},{background:213},{second:true}])
   expect(receiptBounds(sample(opts),200,300)).toBeNull();
 expect(receiptBounds(new Uint8Array(240000),200,300)).toBeNull();
});
it('returns the original file for PDF, decoding or export failures',async()=>{
 const decode=vi.fn().mockRejectedValue(Error('unsupported'));
 vi.stubGlobal('createImageBitmap',decode);
 const pdf=new File(['a'],'file.pdf',{type:'application/pdf'});
 expect(await cropReceipt(pdf)).toBe(pdf);
 expect(decode).not.toHaveBeenCalled();
 const jpg=new File(['a'],'bill.jpg',{type:'image/jpeg'});
 expect(await cropReceipt(jpg)).toBe(jpg);
});
it('exports high resolution crop with a disposable analysis canvas',async()=>{
 const image={width:200,height:300,close:vi.fn()};
 vi.stubGlobal('createImageBitmap',async()=>image);
 const ctx={drawImage:vi.fn(),getImageData:()=>({data:sample()})};
 const canvas={getContext:()=>ctx,toBlob:cb=>cb(new Blob(['cropped']))};
 vi.stubGlobal('document',{createElement:()=>canvas});
 const original=new File(['original'],'bill.png',{type:'image/png'});
 const cropped=await cropReceipt(original);
 expect(cropped.name).toBe('bill-auto.jpg');
 expect(cropped.type).toBe('image/jpeg');
 expect(image.close).toHaveBeenCalledOnce();
 expect(ctx.drawImage).toHaveBeenCalledTimes(2);
 expect(canvas.width).toBe(0);
 canvas.toBlob=cb=>cb(null);
 expect(await cropReceipt(original)).toBe(original);
});
