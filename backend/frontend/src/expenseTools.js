// A receipt and its personal shares all draw on the same underlying cost.
export function bulkSelection(previous, groups, kind, entry, limit=1000) {
  const cases = new Map(Object.values(previous).map(item=>[item.case_id,item]));
  for(const group of groups){
    const current=cases.get(group.case_id);
    if(current?.kind===kind || (!current && cases.size>=limit))continue;
    const source=kind==='receipt'?group.receipt:group.bills.find(b=>b.eligible);
    if(source?.eligible)cases.set(group.case_id,entry(source));
  }
  return Object.fromEntries([...cases.values()].map(item=>[item.kind+':'+item.source_id,item]));
}

export function expenseCsv(report, categories, t) {
  const headings=['Date','Source type','Category','Merchant','Reference','Business reason',
    'Claim amount','Currency','Reference amount','Reference currency','Reference rate','Rate source',
    'Rate date','VAT entered','Paid by','Source','Notes','Company','Report ID','Employee',
    'Report title','Project / client','Cost center','Business purpose','Manager / approver'];
  const ref=report.reference_conversion;
  const rows=report.items.map(i=>[
    i.expense_date,t(i.kind==='bill'?'Personal split share':'Receipt'),t(categories[i.category]||i.category),
    i.merchant,i.invoice_number,i.business_reason,i.claimed_amount,i.currency,i.converted_amount,
    ref?.currency,i.fx_rate,!ref?'':i.currency===ref.currency?'1:1':i.fx_manual?t('Manual rate'):
    (i.fx_provider||ref.provider||'ECB').toUpperCase(),i.fx_date,i.vat_amount,
    t(i.paid_by==='company'?'Company':'Employee'),t(i.kind==='bill'?'Personal split share':'Receipt')+' #'+i.source_id,i.notes,report.company.name,
    report.id,report.employee,report.title,report.details.project,report.details.cost_center,
    report.details.purpose,report.details.approver
  ]);
  function cell(value){
    const raw=String(value??'');
    const safe=/^[\s\u0000-\u001f]*[=+@-]/.test(raw)?"'"+raw:raw;
    return '"'+safe.replaceAll('"','""')+'"';
  }
  return '\uFEFF'+[headings.map(t),...rows].map(row=>row.map(cell).join(',')).join('\r\n');
}

// The Android WebView does not reliably download blob: URLs. Keep the report
// inside the authenticated web session and write sequential chunks to SAF.
export async function saveExpense(blob, filename, saver=globalThis.pruvsReceiptSaver){
  if(!saver){
    const url=URL.createObjectURL(blob);
    const link=document.createElement('a');
    link.href=url;link.download=filename;
    document.body.appendChild(link);
    try{link.click()}finally{link.remove();setTimeout(()=>URL.revokeObjectURL(url),60000)}
    return true;
  }
  const type=blob.type.split(';')[0];
  const {token}=await saver.openReport({type,filename});
  if(!token)return false;
  try{
    const size=192*1024;
    for(let i=0;i<blob.size;i+=size){
      const bytes=new Uint8Array(await blob.slice(i,i+size).arrayBuffer());
      let chunk='';
      for(let j=0;j<bytes.length;j+=8192)chunk+=String.fromCharCode(...bytes.subarray(j,j+8192));
      await saver.writeReport({token,data:btoa(chunk)});
    }
    await saver.closeReport({token});
    return true;
  }catch(error){
    await saver.closeReport({token,abort:true}).catch(()=>{});
    throw error;
  }
}
