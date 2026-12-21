// Detect a bright paper rectangle on a small copy. The output is a padded
// bounding box, so slightly tilted paper keeps all four corners.
export function receiptBounds(rgba,w,h){
  if(Math.min(w,h)<48||rgba.length!==w*h*4)return null;
  const n=w*h,gray=new Uint8Array(n),hist=new Uint32Array(256);
  for(let i=0;i<n;i++){
    const j=i*4;
    if(rgba[j+3]<250)return null;
    const value=(77*rgba[j]+150*rgba[j+1]+29*rgba[j+2])>>8;
    gray[i]=value;hist[value]++;
  }
  function percentile(q){
    let count=0;
    for(let i=0;i<256;i++)if((count+=hist[i])>=q*n)return i;
    return 255;
  }
  const bright=percentile(.93),dark=percentile(.13);
  if(bright<128||bright-dark<38)return null;
  const cutoff=Math.max(dark+.52*(bright-dark),bright-68);
  const seen=new Uint8Array(n),queue=new Int32Array(n);
  let largest=null,second=0;
  for(let i=0;i<n;i++){
    if(seen[i]||gray[i]<cutoff)continue;
    let left=w,right=0,top=h,bottom=0,count=1;
    seen[i]=1;queue[0]=i;
    function add(k){
      if(!seen[k]&&gray[k]>=cutoff){seen[k]=1;queue[count++]=k;}
    }
    for(let j=0;j<count;j++){
      const k=queue[j],x=k%w,y=Math.floor(k/w);
      left=Math.min(x,left);right=Math.max(x,right);top=Math.min(y,top);bottom=Math.max(y,bottom);
      if(x)add(k-1);
      if(x+1<w)add(k+1);
      if(y)add(k-w);
      if(y+1<h)add(k+w);
    }
    if(!largest||count>largest.count){
      second=largest?.count||0;largest={left,right,top,bottom,count};
    }else second=Math.max(second,count);
  }
  if(!largest||largest.count<.11*n||second>largest.count*.22)return null;
  const {left,right,top,bottom,count}=largest;
  const width=right-left+1,height=bottom-top+1,area=width*height;
  if(count/area<.54||width<w*.15||height<h*.15||area>.93*n)return null;
  // Require sustained contrast on every trimmed side, not just a bright spot.
  function edge(a,b,depth,at){
    if(depth<4)return true;
    let strong=0;
    for(let k=a;k<=b;k++){
      const outside=at(k,-3);
      let inside=0;
      for(let d=0;d<Math.min(18,Math.ceil(depth/2)+6);d++)inside=Math.max(inside,at(k,d));
      if(inside>=cutoff&&inside-outside>=26)strong++;
    }
    return strong>=(b-a+1)*.52;
  }
  if(!edge(top,bottom,left,(y,d)=>gray[y*w+left+d])||
     !edge(top,bottom,w-1-right,(y,d)=>gray[y*w+right-d])||
     !edge(left,right,top,(x,d)=>gray[(top+d)*w+x])||
     !edge(left,right,h-1-bottom,(x,d)=>gray[(bottom-d)*w+x]))return null;
  // Reject blank objects. Look for multiple printed rows inside the paper.
  let rows=0;
  for(let y=top+2;y<bottom-1;y++){
    let ink=0;
    for(let x=left+2;x<right-1;x++){
      const i=y*w+x;
      if(gray[i]<bright-42&&gray[i-2]>=cutoff&&gray[i+2]>=cutoff)ink++;
    }
    if(ink>=2)rows++;
  }
  if(rows<3)return null;
  const pad=Math.max(3,Math.ceil(.026*Math.max(width,height)));
  const x=Math.max(0,left-pad),y=Math.max(0,top-pad);
  const endX=Math.min(w,right+1+pad),endY=Math.min(h,bottom+1+pad);
  if((endX-x)*(endY-y)>.94*n)return null;
  return {x:x/w,y:y/h,w:(endX-x)/w,h:(endY-y)/h};
}

export async function cropReceipt(file){
  if(!file.type.startsWith('image/')||typeof createImageBitmap!=='function')return file;
  let image,canvas;
  try{
    image=await createImageBitmap(file);
    const {width,height}=image;
    const scale=Math.min(1,420/Math.max(width,height));
    const w=Math.round(width*scale),h=Math.round(height*scale);
    canvas=document.createElement('canvas');
    canvas.width=w;canvas.height=h;
    const ctx=canvas.getContext('2d',{willReadFrequently:true});
    ctx.drawImage(image,0,0,w,h);
    const box=receiptBounds(ctx.getImageData(0,0,w,h).data,w,h);
    if(!box)return file;
    const x=Math.floor(box.x*width),y=Math.floor(box.y*height);
    const sw=Math.min(width,Math.ceil((box.x+box.w)*width))-x;
    const sh=Math.min(height,Math.ceil((box.y+box.h)*height))-y;
    const ratio=Math.min(1,4096/Math.max(sw,sh),Math.sqrt(10000000/(sw*sh)));
    canvas.width=Math.round(sw*ratio);canvas.height=Math.round(sh*ratio);
    ctx.drawImage(image,x,y,sw,sh,0,0,canvas.width,canvas.height);
    const encode=q=>new Promise(resolve=>canvas.toBlob(resolve,'image/jpeg',q));
    let blob=await encode(.93);
    if(blob?.size>3*1024*1024 || blob?.size>file.size)blob=await encode(.87);
    if(!blob?.size||blob.size>10*1024*1024)return file;
    return new File([blob],file.name.replace(/\.[^.]+$/,'')+'-auto.jpg',{type:'image/jpeg'});
  }catch{return file;}
  finally{image?.close?.();if(canvas){canvas.width=canvas.height=0;}}
}
