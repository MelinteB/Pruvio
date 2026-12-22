// Only the generated report is fetched from Pruvs. Device photos never enter
// an HTTP request or persistent browser storage in this flow.
export async function appendPictures(blob, attachments, report, ro, decode=createImageBitmap){
  const {PDFDocument,StandardFonts,PDFName}=await import('pdf-lib');
  const doc=await PDFDocument.load(await blob.arrayBuffer());
  const font=await doc.embedFont(StandardFonts.HelveticaBold);
  const links=new Map();
  for(const page of doc.getPages()){
    for(const ref of page.node.Annots()?.asArray()||[]){
      const annotation=doc.context.lookup(ref);
      const action=doc.context.lookup(annotation.get(PDFName.of('A')));
      const uri=action?.get?.(PDFName.of('URI'))?.decodeText?.();
      if(!uri?.startsWith('https://pruvs.io/expenses/'+report.id+'?receipt='))continue;
      if(!links.has(uri))links.set(uri,[]);
      links.get(uri).push(annotation);
    }
  }
  let pages=0,bytes=0;
  for(const [key,file] of Object.entries(attachments)){
    const index=Number(key), item=report.items[index];
    if(!item||!file)throw Error('Missing expense');
    const bitmap=await decode(file);
    try{
      if(!bitmap.width||!bitmap.height||bitmap.width*bitmap.height>32000000)throw Error('Image size');
      const width=Math.min(bitmap.width,1500);
      const strip=Math.max(1,Math.floor(bitmap.width*1.35));
      for(let y=0;y<bitmap.height;y+=strip){
        if(++pages>100)throw Error('Document size');
        const height=Math.min(strip,bitmap.height-y);
        const canvas=document.createElement('canvas');
        canvas.width=width;canvas.height=Math.max(1,Math.round(height*width/bitmap.width));
        const ctx=canvas.getContext('2d',{alpha:false});
        ctx.fillStyle='#fff';ctx.fillRect(0,0,width,canvas.height);
        ctx.drawImage(bitmap,0,y,bitmap.width,height,0,0,width,canvas.height);
        const jpeg=await new Promise(resolve=>canvas.toBlob(resolve,'image/jpeg',.92));
        canvas.width=canvas.height=0;
        if(!jpeg||(bytes+=jpeg.size)>50*1024*1024)throw Error('Document size');
        const image=await doc.embedJpg(await jpeg.arrayBuffer());
        const page=doc.addPage([595,842]);
        if(y===0){
          for(const link of links.get('https://pruvs.io/expenses/'+report.id+'?receipt='+(index+1))||[]){
            link.delete(PDFName.of('A'));
            link.set(PDFName.of('Dest'),doc.context.obj([page.ref,PDFName.of('Fit')]));
          }
        }
        const size=image.scaleToFit(495,700);
        const amount=ro?String(item.claimed_amount).replace('.',','):item.claimed_amount;
        const day=ro?item.expense_date.split('-').reverse().join('.'):item.expense_date;
        page.drawText((ro?'Decont':'Report')+' #'+report.id+'   /   '+(ro?'Bon':'Receipt')+' #'+(index+1)+
          '    |    '+day+'    |    '+amount+' '+item.currency,{font,size:11,x:50,y:792});
        page.drawImage(image,{x:(595-size.width)/2,y:760-size.height,...size});
      }
    }finally{bitmap.close()}
  }
  return new Blob([await doc.save()],{type:'application/pdf'});
}
