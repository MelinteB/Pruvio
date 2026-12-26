// Match the report API's two-decimal precision. Sum integer minor units per currency.
function cents(value){
  const raw=String(value??'').trim();
  if(!/^(?:\d+(?:\.\d{0,2})?|\.\d{1,2})$/.test(raw)||Number(raw)>1e9)return null;
  return Math.round(Number(raw)*100);
}
export function reviewExpenses(items,groups,details){
  const rows=new Map();
  for(const g of groups)for(const s of [g.receipt,...g.bills])if(s)rows.set(s.kind+':'+s.source_id,s);
  const totals=new Map(), seen=new Set();
  if(details.return_date&&details.departure_date&&details.return_date<details.departure_date)
    return {error:'Return date must follow departure date.'};
  for(const item of items){
    const key=item.kind+':'+item.source_id;
    const source=rows.get(key);
    const claim=cents(item.claimed_amount),vat=cents(item.vat_amount||'0');
    if(!source?.eligible||!claim||claim>cents(source.available_amount))
      return {key,error:'Enter a positive claim within the available amount.'};
    if(vat===null||vat>claim)return {key,error:'VAT cannot exceed the claim. Use up to two decimals.'};
    if(!item.expense_date)return {key,error:'Choose an expense date.'};
    const day=new Date(item.expense_date+'T00:00:00Z');
    if(!/^\d{4}-\d{2}-\d{2}$/.test(item.expense_date)||!Number.isFinite(day.getTime())||day.toISOString().slice(0,10)!==item.expense_date)
      return {key,error:'Check the expense date.'};
    if(source.case_id!=null){
      if(seen.has(source.case_id))return {key,error:'Refresh your sources. A receipt can only be claimed once in a report.'};
      seen.add(source.case_id);
    }
    const currency=source.currency;
    const entry=totals.get(currency)||{currency,total:0,employee:0,advance:0,vat:0};
    entry.total+=claim;entry.vat+=vat;
    if(item.paid_by==='employee')entry.employee+=claim;
    totals.set(currency,entry);
  }
  const advance=cents(details.advance_amount||'0');
  if(advance===null)return {error:'Check the advance amount.'};
  if(advance){
    if(!/^[a-z]{3}$/i.test(details.advance_currency||''))return {error:'Select a reference currency for the advance.'};
    const row=totals.get(details.advance_currency?.toUpperCase());
    if(!row?.employee)return {error:'Advance currency must match an employee-paid expense currency.'};
    row.advance=advance;
  }
  return {rows:[...totals.values()]};
}
