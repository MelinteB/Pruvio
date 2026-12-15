// Adapt older Core styles at build time without scanning the live DOM. New work
// uses semantic tokens directly. Preserve the light declaration as the fallback.
function tone(token,property){
 const hex=token==='white'?'ffffff':token==='black'?'000000':token.slice(1);
 const rgb=hex.length<=4?[...hex].map(v=>v+v).join(''):hex;
 const [r,g,b,a=255]=rgb.match(/../g).map(x=>parseInt(x,16));
 if(a<140)return token;
 const light=(r*3+g*6+b)/10;
 let name;
 if(property==='color'||property==='-webkit-text-fill-color'){
   if(light>175)return token;
   if(light>=110&&light<=156&&b>=r&&b-r<60&&a===255)token='#50617b';
   if(g>r+26&&g>b+4)name='ok';
   else if(r>g+42)name=b>g-62?'error':'warn';
   else if(b>r+75)name='link';
   else name=light>82?'secondary':'text';
 }else if(property.startsWith('border')||property==='outline'){
   if(light>165)name='edge';
 }else if(light>=176){
   name=light>=246?'panel':light>=224?'field':'raised';
 }
 return name?'var(--night-'+name+','+token+')':token;
}
export const themePalette={
 postcssPlugin:'pruvs-core-palette',
 Once(root){
  if(/(appearance|panorama)\.css$/.test(root.source?.input.file||''))return;
  root.walkDecls(decl=>{
   if(!/^(color|-webkit-text-fill-color|background(-color|-image)?|border([a-z-]+)?|outline)$/.test(decl.prop))return;
   if(/url\(|var\(--night-/.test(decl.value))return;
   if(/pruvs-v7151-voucher.*svg|pruvs-invite-qr|qr-code|qr-code-wrap|campaign-creative-media|pruvs-campaign-media-carousel/.test(decl.parent.selector||''))return;
   decl.value=decl.value.replace(/#[a-f\d]{3,8}\b|\bwhite\b|\bblack\b/gi,value=>tone(value.toLowerCase(),decl.prop));
  });
 }
};
