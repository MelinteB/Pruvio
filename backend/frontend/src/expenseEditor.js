// Retain selected sources when paging or changing the scan period.
export const sourceKey=s=>s.kind+':'+s.source_id;
export function selectedGroups(groups,items,cache){
  const retained=new Map(Object.values(items).map(i=>[i.case_id,cache.get(sourceKey(i))]).filter(([,s])=>s));
  const result=groups.map(g=>{
    const s=retained.get(g.case_id);
    retained.delete(g.case_id);
    if(!s)return g;
    if(s.kind==='receipt')return g.receipt?g:{...g,receipt:s};
    return g.bills.some(b=>b.source_id===s.source_id)?g:{...g,bills:[...g.bills,s]};
  });
  for(const s of retained.values())result.push({case_id:s.case_id,title:s.merchant,
    receipt:s.kind==='receipt'?s:null,bills:s.kind==='bill'?[s]:[]});
  return result;
}

export function editableClaim(s){
  const {kind,source_id,case_id,category,claimed_amount,vat_amount,paid_by,expense_date,
    business_reason='',invoice_number='',notes=''}=s;
  return {kind,source_id,case_id,category,claimed_amount,vat_amount,paid_by,expense_date,
    business_reason,invoice_number,notes};
}

const examples={
  purpose:['Meet the client to review the project','Întâlnire cu clientul pentru evaluarea proiectului'],
  origin:['Bucharest','București'],destination:['Cluj-Napoca','Cluj-Napoca'],
  project:['Client onboarding','Integrare client'],cost_center:['Sales','Vânzări'],
  approver:['Alex Popescu','Alex Popescu'],accommodation:['Two nights near the office','Două nopți lângă birou'],
  taxi_outbound:['Airport to hotel','Aeroport – hotel'],taxi_return:['Hotel to airport','Hotel – aeroport'],
  flight_outbound:['Bucharest – Cluj','București – Cluj'],flight_return:['Cluj – Bucharest','Cluj – București'],
  restaurant_attendees:['Client and project team','Client și echipa de proiect'],
  other_notes:['Travel for the project review','Deplasare pentru evaluarea proiectului'],
  business_reason:['Transport to client meeting','Transport la întâlnirea cu clientul'],
  notes:['Project team travel','Deplasarea echipei de proiect']
};
export function suggestion(key,ro,details){
  if(key==='title')return [details.purpose|| (ro?'Deplasare':'Business trip'),details.destination,details.departure_date].filter(Boolean).join(' · ').slice(0,180);
  return examples[key]?.[ro?1:0];
}
