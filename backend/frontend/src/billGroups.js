const round=value=>Number(value.toFixed(3));

// Keep the original line IDs for edits, refunds and participant allocations.
export function groupLines(items){
  const buckets=new Map();
  for(const item of items){
    const name=String(item.name??'').normalize('NFC').trim().replace(/\s+/gu,' ').toLowerCase();
    const price=Number(item.unit_price);
    const key=name&&item.unit_price!=null&&String(item.unit_price).trim()&&Number.isFinite(price)
      ? JSON.stringify([name,price,item.currency||'']) : 'line:'+item.item_id;
    if(!buckets.has(key))buckets.set(key,[]);
    buckets.get(key).push(item);
  }
  return Array.from(buckets.values(),lines=>{
    if(lines.length===1)return lines[0];
    const totals=new Map();
    for(const line of lines)for(const a of line.assignments||[]){
      const prev=totals.get(a.participant_id);
      totals.set(a.participant_id,{...a,quantity:round((prev?.quantity||0)+Number(a.quantity||0)),
        amount:round((prev?.amount||0)+Number(a.amount||0))});
    }
    const sum=key=>round(lines.reduce((n,line)=>n+Number(line[key]||0),0));
    return {...lines[0],lines,quantity:sum('quantity'),remaining_quantity:sum('remaining_quantity'),
      total_price:sum('total_price'),assignments:[...totals.values()],shared_item:lines.some(line=>line.shared_item)};
  });
}

// Preserve current choices. Add in receipt order and remove from the last selected line first.
export function applyQuantity(quantities,item,target){
  if(!item.lines){quantities[item.item_id]=target;return}
  if(item.shared_item)return;
  let delta=round(target-item.lines.reduce((sum,line)=>sum+Number(quantities[line.item_id]||0),0));
  for(const line of delta<0?[...item.lines].reverse():item.lines){
    if(!delta)break;
    const own=Number(quantities[line.item_id]||0);
    const change=Math.max(-own,Math.min(delta,Math.max(0,Number(line.remaining_quantity))));
    quantities[line.item_id]=round(own+change);
    delta=round(delta-change);
  }
}
