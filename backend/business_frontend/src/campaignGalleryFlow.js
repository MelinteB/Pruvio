export function canGenerateGalleryPicture({count,programId,draftPreview,headline,busy,artworkReady}){
  return count<5&&Boolean(programId&&draftPreview&&headline.trim())&&!busy&&artworkReady!==false;
}
export async function importGalleryPhotos(selected,importOne,onImported){
  const imported=[],failed=[];
  for(const candidate of selected){
    try{
      const asset=await importOne(candidate);
      if(!asset?.media_key||!asset?.media_url)throw new Error('Photo was not saved');
      imported.push(asset);onImported(asset,candidate);
    }catch(error){
      failed.push({url:candidate.url,status:error.status||0});
      if(error.status===401||error.status===403)break;
    }
  }
  return {imported,failed};
}
