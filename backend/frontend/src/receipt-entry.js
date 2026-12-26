export const cleanName = name => name.trim().replace(/\s+/g,' ');

export function decimal(value) {
  let text = String(value).trim();
  if ((text.match(/[.,]/g)||[]).length>1) return text;
  text = text.replace(',', '.');
  if (/^\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:\.\d*)?$/.test(text))
    text = text.replace(/\s/g,'');
  if (/^\d+\.$/.test(text)) return text.slice(0,-1);
  return text.startsWith('.') ? '0'+text : text;
}

export function draftRow(row={}) {
  if(Number(row.total_price)<0 && Number(row.quantity??1)===1)
    return {name:cleanName(String(row.name||'')),kind:'discount',quantity:'1',
      unit_price:String(-Number(row.total_price)),detected:row.total_price};
  const quantity=decimal(row.quantity ?? 1);
  const unit_price=row.unit_price == null ?
    (row.total_price && Number(quantity)>0 ? String(Number((row.total_price/Number(quantity)).toFixed(2))) : '') :
    decimal(row.unit_price).replace(/^(\d+)\.00?$/, '$1').replace(/^(\d+\.\d)0$/, '$1');
  return {name:cleanName(String(row.name || '')),quantity,unit_price,detected:row.total_price};
}

export function amount(row) {
  const qty=decimal(row.quantity), price=decimal(row.unit_price);
  if(!/^\d{1,5}(\.\d{1,3})?$/.test(qty)||!/^\d{1,7}(\.\d{1,2})?$/.test(price))return 0;
  const units = BigInt(Math.round(Number(qty)*1000));
  const cents = BigInt(Math.round(Number(price)*100));
  const value=Number((units*cents+500n)/1000n);
  return row.kind==='discount' && value ? -value : value;
}


export function reviewItem({name,quantity,unit_price,kind}) {
  return {...(kind==='discount'?{kind}:{}),name:cleanName(name),quantity:decimal(quantity),unit_price:decimal(unit_price)};
}
