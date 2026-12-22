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
    t(i.paid_by==='company'?'Company':'Employee'),i.kind+' #'+i.source_id,i.notes,report.company.name,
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
