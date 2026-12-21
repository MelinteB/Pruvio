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
  if (Number(row.total_price)<0) return {
    name:cleanName(String(row.name||'')), kind:'discount', quantity:'1',
    unit_price:String(-Number(row.total_price)), detected:row.total_price
  };
  const quantity=decimal(row.quantity ?? 1);
  const unit_price=row.unit_price == null ?
    (row.total_price && Number(quantity)>0 ? String(Number((row.total_price/Number(quantity)).toFixed(2))) : '') :
    decimal(row.unit_price).replace(/^(\d+)\.00?$/, '$1').replace(/^(\d+\.\d)0$/, '$1');
  const item={name:cleanName(String(row.name || '')),quantity,unit_price,detected:row.total_price};
  const saving=-Math.round(Number(row.line_adjustment_total)*100);
  if(saving>0 && Number(quantity)>0) {
    const gross=Math.round(Number(row.total_price)*100)+saving;
    const original={...item,unit_price:(gross/100/Number(quantity)).toFixed(2)};
    if(grossAmount(original)===gross && gross>saving)
      return {...original,discount:(saving/100).toFixed(2)};
    item.included=saving;
  }
  return item;
}

export function grossAmount(row) {
  const qty=decimal(row.quantity), price=decimal(row.unit_price);
  if(!/^\d{1,5}(\.\d{1,3})?$/.test(qty)||!/^\d{1,7}(\.\d{1,2})?$/.test(price))return 0;
  const units = BigInt(Math.round(Number(qty)*1000));
  const cents = BigInt(Math.round(Number(price)*100));
  return Number((units*cents+500n)/1000n);
}


export function amount(row) {
  const gross=grossAmount(row);
  if(row.kind==='discount') return gross ? -gross : 0;
  if(row.discount==null) return gross;
  const saving=grossAmount({quantity:1,unit_price:row.discount});
  return saving>0 && saving<gross ? gross-saving : 0;
}

export function reviewItem({name,quantity,unit_price,kind,discount}) {
  const item={name:cleanName(name),quantity:decimal(quantity),unit_price:decimal(unit_price)};
  if(kind==='discount') item.kind=kind;
  else if(discount!=null) item.discount=decimal(discount);
  return item;
}
