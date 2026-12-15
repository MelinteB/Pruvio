// Decode locally; never send camera frames or QR contents to external services.
export function normalizeVoucherCode(value){
 const normalized=String(value??'').trim().toUpperCase();
 return /^[0-9A-F]{12}$/.test(normalized)?normalized:null;
}
export async function makeVoucherDecoder(){
 let native=null;
 try{
  if(globalThis.BarcodeDetector){
   const formats=await globalThis.BarcodeDetector.getSupportedFormats?.();
   if(!formats||formats.includes('qr_code'))native=new globalThis.BarcodeDetector({formats:['qr_code']});
  }
 }catch{}
 let fallback=null;
 return async function decode(source,canvas){
  let invalid=null;
  if(native){
   try{
    const codes=await native.detect(source);
    for(const entry of codes){const value=entry.rawValue;if(normalizeVoucherCode(value))return value;if(value)invalid=value;}
   }catch{}
  }
  const w=source.videoWidth||source.naturalWidth||source.width,h=source.videoHeight||source.naturalHeight||source.height;
  if(!w||!h)return invalid;
  const scale=Math.min(1,1440/Math.max(w,h));
  canvas.width=Math.max(1,Math.round(w*scale));canvas.height=Math.max(1,Math.round(h*scale));
  const ctx=canvas.getContext('2d',{willReadFrequently:true});
  if(!ctx)return invalid;
  ctx.drawImage(source,0,0,canvas.width,canvas.height);
  const pixels=ctx.getImageData(0,0,canvas.width,canvas.height);
  fallback??=(await import('jsqr')).default;
  const result=fallback(pixels.data,pixels.width,pixels.height,{inversionAttempts:'attemptBoth'});
  return result?.data||invalid;
 };
}
export async function readVoucherPhoto(file){
 let image,objectUrl;
 try{
  if(globalThis.createImageBitmap){try{image=await createImageBitmap(file)}catch{}}
  if(!image){
   objectUrl=URL.createObjectURL(file);
   image=await new Promise((resolve,reject)=>{const img=new Image();img.onload=()=>resolve(img);img.onerror=()=>reject(Error('This photo could not be opened. Try a JPEG or PNG.'));img.src=objectUrl});
  }
  const decode=await makeVoucherDecoder();
  return await decode(image,document.createElement('canvas'));
 }finally{image?.close?.();if(objectUrl)URL.revokeObjectURL(objectUrl)}
}
