// Estimate paper against its surroundings in a small preview. Never crop the original.
export function receiptFrame({width:w,height:h,data}, previous) {
  const size=w*h, gray=new Uint8Array(size), histogram=new Uint32Array(256);
  for(let i=0;i<size;i++){
    gray[i]=(data[i*4]+2*data[i*4+1]+data[i*4+2])>>2;
    histogram[gray[i]]++;
  }
  function percentile(p){
    let n=0;
    for(let i=0;i<256;i++) if((n+=histogram[i])>=size*p)return i;
  }
  const low=percentile(.12),high=percentile(.92);
  if(high<105)return {hint:'dark'};
  // A pale tabletop can have only a small brightness gap to the paper.
  // Require a coherent interior shape before accepting a low-contrast candidate.
  const pale=high-low<25;
  if(high-low<12)return {hint:'contrast'};
  const threshold=low+.54*(high-low);
  const queue=new Int32Array(size);
  let largest=0, corners;
  for(let start=0;start<size;start++){
    if(gray[start]<threshold)continue;
    let count=0;
    const points=[null,null,null,null],best=[-Infinity,-Infinity,-Infinity,-Infinity];
    function visit(i){
      if(gray[i]>=threshold){gray[i]=0;queue[count++]=i}
    }
    visit(start);
    for(let j=0;j<count;j++){
      const i=queue[j],x=i%w,y=Math.floor(i/w);
      if(x)visit(i-1);
      if(x<w-1)visit(i+1);
      if(i>=w)visit(i-w);
      if(i<size-w)visit(i+w);
      const scores=[-x-y,x-y,x+y,y-x];
      for(let k=0;k<4;k++)if(scores[k]>best[k]){
        best[k]=scores[k];points[k]=[x/w,y/h];
      }
    }
    if(count>largest){largest=count;corners=points}
  }
  if(largest<size*.045)return {hint:'find'};
  const area=corners.reduce((sum,[x,y],i)=>{
    const [u,v]=corners[(i+1)%4];
    return sum+x*v-y*u;
  },0)/2;
  if(area<.04||largest<size*area*.55||largest>size*area*1.25)return {hint:'find'};
  const moved=!previous||corners.some(([x,y],i)=>
    Math.hypot(previous[i][0]-x,previous[i][1]-y)>.022);
  const clipped=corners.flat().some(v=>v<.025||v>.975);
  const span=Math.max(...[0,1].map(k=>Math.max(...corners.map(p=>p[k]))-Math.min(...corners.map(p=>p[k]))));
  if(pale&&clipped)return {hint:'contrast'};
  return {corners,hint:clipped?'back':span<.69?'closer':moved?'steady':'ready'};
}

// Request point metering only after the paper has settled. Some WebViews
// expose continuous AF but silently ignore pointsOfInterest.
export function receiptFocus(track){
  let target, pending=false, last=-Infinity, points=true;
  const caps=track.getCapabilities?.()||{};
  const continuous=caps.focusMode?.includes('continuous');
  const single=caps.focusMode?.includes('single-shot');
  return async (corners,now)=>{
    if(!corners||pending||!track.applyConstraints||now-last<1200)return;
    const x=corners.reduce((sum,p)=>sum+p[0],0)/4;
    const y=corners.reduce((sum,p)=>sum+p[1],0)/4;
    const span=Math.hypot(corners[0][0]-corners[2][0],corners[0][1]-corners[2][1]);
    if(target&&Math.hypot(x-target.x,y-target.y)<.055&&Math.abs(span-target.span)<.09)return;
    pending=true;
    last=now;
    target={x,y,span};
    const options=continuous?{focusMode:'continuous'}:single?{focusMode:'single-shot'}:{};
    if(points)options.pointsOfInterest=[{x,y}];
    try{
      if(Object.keys(options).length)await track.applyConstraints({advanced:[options]});
    }catch{
      points=false;
      if(continuous)try{await track.applyConstraints({advanced:[{focusMode:'continuous'}]})}catch{}
    }finally{pending=false}
  };
}

// Sample text at capture resolution, excluding paper edges and the background.
export function softText({data,width:w,height:h}){
  let edges=0,detail=0;
  for(let y=1;y<h-1;y+=2)for(let x=1;x<w-1;x++){
    const i=4*(y*w+x)+1;
    const gradient=Math.abs(data[i+4]-data[i-4]);
    if(gradient<12)continue;
    edges++;
    detail+=Math.abs(2*data[i]-data[i-4]-data[i+4]);
  }
  return edges<.002*w*h||detail/edges<7;
}

export function paperAngle(corners){
  const sides=corners.map(([x,y],i)=>{
    const [u,v]=corners[(i+1)%4];
    return Math.hypot(u-x,v-y);
  });
  const ratio=(a,b)=>Math.max(a,b)/Math.min(a,b);
  return ratio(sides[0],sides[2])>1.23||ratio(sides[1],sides[3])>1.23;
}

// Flag local white clipping against darker paper, not uniform white stock.
export function unevenLight({data,width,height}){
  let bright=0,shadow=0;
  for(let y=0;y<height;y+=4)for(let x=0;x<width;x+=4){
    const i=4*(y*width+x);
    if(Math.min(data[i],data[i+1],data[i+2])>=252)bright++;
    if(data[i+1]>80&&data[i+1]<175)shadow++;
  }
  const count=Math.ceil(width/4)*Math.ceil(height/4);
  return bright>.16*count&&shadow>.25*count;
}

// Some browsers expose ImageCapture but only support grabFrame. Keep the
// exact preview frame as fallback when still capture fails or loses detail.
export async function receiptStill(track,width,height,Capture=globalThis.ImageCapture,decode=globalThis.createImageBitmap){
  if(!Capture||!track||!decode)return null;
  let bitmap,timer;
  try{
    const camera=new Capture(track);
    const photo=await Promise.race([
      camera.takePhoto(),
      new Promise(resolve=>{timer=setTimeout(()=>resolve(null),4000)})
    ]);
    if(!photo?.size||photo.type!=='image/jpeg'||photo.size>10*1024*1024)return null;
    bitmap=await decode(photo);
    if(bitmap.width<width||bitmap.height<height||
       bitmap.width*bitmap.height>20000000||
       (bitmap.width>bitmap.height)!==(width>height))return null;
    return photo;
  }catch{return null}
  finally{clearTimeout(timer);bitmap?.close?.()}
}

// Check the right-hand digits at three heights, independently of central text.
// Ignore a single blank area, e.g. a logo or white space below the total.
export function priceFocus(c,w,h,read){
  let soft=0;
  for(const t of [.28,.5,.72]){
    const lerp=(a,b)=>a+(b-a)*t;
    const left=lerp(c[0][0],c[3][0]), right=lerp(c[1][0],c[2][0]);
    const x=(left*.17+right*.83)*w, y=lerp(c[1][1],c[2][1])*h;
    const pw=Math.min(240,Math.floor((right-left)*w*.22));
    const ph=Math.min(220,Math.floor((c[2][1]-c[1][1])*h*.16));
    if(pw<24||ph<24||softText(read(Math.round(x-pw/2),Math.round(y-ph/2),pw,ph)))soft++;
  }
  return soft<2;
}
