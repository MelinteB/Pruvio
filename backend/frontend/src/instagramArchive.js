import {ZipReader,BlobReader} from '@zip.js/zip.js/lib/zip-native.js'

// Read only profile images. Never upload the archive, filenames or metadata.
export async function profilePhotos(file,portrait){
 if(file.size>512*1024*1024)throw Error('Choose a smaller Instagram export or select the extracted profile photo directly.')
 const archive=new ZipReader(new BlobReader(file),{useWebWorkers:false})
 try{
   const candidates=[]
   let n=0
   for await(const entry of archive.getEntriesGenerator()){
     if(++n>25000)throw Error('Too many files. Export only your profile information.')
     if(!entry.encrypted&&entry.uncompressedSize<=12000000&&/(^|\/)media\/(profile|profile_photos)\/[^/]+\.(jpe?g|png|webp)$/i.test(entry.filename))candidates.push(entry)
   }
   const photos=[]
   for(const entry of candidates.sort((a,b)=>b.lastModDate-a.lastModDate).slice(0,4)){
     const type=/png$/i.test(entry.filename)?'image/png':/webp$/i.test(entry.filename)?'image/webp':'image/jpeg'
     const chunks=[]
     let size=0
     const sink=new WritableStream({write(chunk){
       size+=chunk.length
       if(size>12000000)throw Error('Photo too large.')
       chunks.push(chunk)
     }})
     try{
       await entry.getData(sink,{checkSignature:true})
       photos.push(await portrait(new Blob(chunks,{type})))
     }catch{/* Skip corrupt or undersized photos. */}
   }
   if(!photos.length)throw Error('No usable Instagram profile photos found. Extract your export and choose a JPG, PNG or WebP from the profile folder.')
   return photos
 }finally{await archive.close()}
}
