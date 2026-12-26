import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {canGenerateGalleryPicture,importGalleryPhotos} from '../src/campaignGalleryFlow.js';
const ready={count:0,programId:'program',draftPreview:{visual_brief:'test'},headline:'A campaign',busy:false,artworkReady:true};
test('gallery generation works after AI copy and respects capacity and readiness',()=>{
 assert.equal(canGenerateGalleryPicture(ready),true);
 assert.equal(canGenerateGalleryPicture({...ready,count:4}),true);
 for(const change of [{count:5},{busy:true},{draftPreview:null},{artworkReady:false},{programId:''}])
   assert.equal(canGenerateGalleryPicture({...ready,...change}),false);
});
test('unsupported website photo does not discard successful imports or stop later photos',async()=>{
 const selected=['a','b','c'].map(url=>({url}));
 const saved=[];
 const result=await importGalleryPhotos(selected,async candidate=>{
   if(candidate.url==='b')throw Object.assign(new Error('unsupported'),{status:415});
   return {media_key:candidate.url,media_url:'https://example.test/'+candidate.url};
 },(asset,candidate)=>saved.push(candidate.url));
 assert.deepEqual(saved,['a','c']);
 assert.deepEqual(result.failed,[{url:'b',status:415}]);
 assert.equal(result.imported.length,2);
});
test('import action follows the photo selection grid for both formats',()=>{
 const source=readFileSync(new URL('../src/PromotionConsole.jsx',import.meta.url),'utf8');
 assert.ok(source.indexOf('Restaurant website photo options')<source.indexOf('className="pruvs-website-import-actions"'));
 assert.ok(source.includes("const galleryMode=creativeFormat==='gallery'||gallery.length>0;"));
 assert.ok(source.includes("galleryMode?'checkbox':'radio'"));
 assert.ok(source.includes("galleryMode?importSelectedWebsiteImages()"));
 assert.ok(source.includes('Import selected photos ({count})'));
});
