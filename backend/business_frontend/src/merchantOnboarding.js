// Derive a location-specific journey from merchant-scoped server records.
export function onboardingState({stores=[],programs=[],promotions=[],selectedLocation='',selectedProgram='',now=Date.now()}={}){
 const locations=stores.filter(s=>s.active&&!s.archived);
 const location=locations.find(s=>s.id===selectedLocation)||locations[0]||null;
 const candidates=location?programs.filter(p=>p.store_id===location.id&&['draft','published','paused'].includes(p.status)):[];
 const isLive=c=>c.status==='published'&&c.is_live===true&&(!c.expires_at||Date.parse(c.expires_at)>now);
 const active=promotions.find(c=>isLive(c)&&candidates.some(p=>p.id===c.program_id&&p.status==='published'));
 const program=candidates.find(p=>p.id===selectedProgram)||candidates.find(p=>p.id===active?.program_id)||candidates.find(p=>p.status==='published')||candidates[0]||null;
 const drafts=program?promotions.filter(c=>c.program_id===program.id&&['draft','paused','published'].includes(c.status)):[];
 const campaign=drafts.find(isLive)||drafts.find(c=>c.status==='draft')||drafts[0]||null;
 const loyaltyReady=program?.status==='published';
 return {locations,location,candidates,program,campaign,steps:[
 {id:'location',done:!!location,enabled:true},
 {id:'loyalty',done:!!loyaltyReady,enabled:!!location},
 {id:'campaign',done:!!(loyaltyReady&&campaign),enabled:!!loyaltyReady},
 {id:'publish',done:!!(loyaltyReady&&campaign&&isLive(campaign)),enabled:!!(loyaltyReady&&campaign)}
 ]};
}
