import {Mark} from './Motion';
import {QRCodeSVG} from 'qrcode.react';
import CompanyProfiles,{CompanyMark} from './CompanyProfiles';
import {reviewExpenses} from './expenseReview';
import { t } from './i18n';
import {FileText} from 'lucide-react';
import React, { useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { request, send, money, headers } from './api';
import { Title, Panel, Field, Check, Message, Spinner, Empty, useLoad, useApp } from './common';
import {initialDetails,detailLabels} from './expenseFields';
import {TripProfilesDialog} from './TripProfiles';

const categories={flight_outbound:'Outbound flight',flight_return:'Return flight',taxi_outbound:'Taxi to destination',taxi_return:'Taxi from destination',ground_transport:'Ground transport',accommodation:'Accommodation',restaurant:'Restaurant / meals',parking:'Parking',tolls:'Tolls',fuel:'Fuel',public_transport:'Public transport',client_meeting:'Client meeting',other:'Other'};

export function Expenses(){
  const reports=useLoad(()=>request('/expenses/reports'),[]);
  return <><Title eyebrow={t("EXPENSES" )} title={t('Expense reports')} action={<div className="row wrap"><Link className="secondary" to="/account/companies">{t('Companies & logos')}</Link><Link className="primary" to="/expenses/new">{t('Create expense report')}</Link></div>}/>
    {reports.error&&<Message error={reports.error}/>}{reports.loading?<Spinner/>:<Panel title={t('Previous reports')}>{reports.data?.map(r=><Link className="list-row report-row" key={r.id} to={'/expenses/'+r.id}><FileText aria-hidden="true"/><strong className="grow">#{r.id} · {r.title}</strong><small>{new Date(r.created_at+'Z').toLocaleDateString(document.documentElement.lang||undefined)}</small></Link>)}{!reports.data?.length&&<Empty>{t('No expense reports yet.')}</Empty>}</Panel>}</>
}

export function ExpenseNew(){
  const nav=useNavigate(),{config,membership,refreshMembership}=useApp()||{};
  const companies=useLoad(()=>request('/expenses/companies'),[]);
  const trips=useLoad(()=>request('/expenses/trip-profiles'),[]);
  const [groups,setGroups]=useState([]),[offset,setOffset]=useState(0),[hasMore,setHasMore]=useState(true),[loading,setLoading]=useState(true);
  const [company,setCompany]=useState(''),[trip,setTrip]=useState(''),[title,setTitle]=useState(''),[details,setDetails]=useState(initialDetails),[items,setItems]=useState({}),[reportCurrency,setReportCurrency]=useState('RON'),[fxProvider,setFxProvider]=useState('bnr'),[fxOpen,setFxOpen]=useState(false),[overrides,setOverrides]=useState({}),[fxPreviews,setFxPreviews]=useState({}),[fxError,setFxError]=useState('');
  const fxRevision=useRef(0);
  const [fxLoading,setFxLoading]=useState(false);
  const [onlySelected,setOnlySelected]=useState(false);
  const [periodStart,setPeriodStart]=useState(''),[periodEnd,setPeriodEnd]=useState('');
  const [showTripEditor,setShowTripEditor]=useState(false);
  const tripButton=useRef(null);
  const [error,setError]=useState(''),[busy,setBusy]=useState(false),[useCredits,setUseCredits]=useState(false);
  const [addingCompany,setAddingCompany]=useState(false);
  const [saveError,setSaveError]=useState('');
  const [retry,setRetry]=useState(0);
  const submitting=useRef(false);
  const usage=membership?.usage?.expense_report;
  const price=usage?.extra_pc??membership?.pc_costs?.expense_report;
  const exhausted=usage?.remaining===0;
  const canSpend=Number.isFinite(price)&&price>=0&&(membership?.credits??0)>=price;
  const selectedCompany=companies.data?.find(p=>p.id===Number(company));
  useEffect(()=>{
    if(!company&&companies.data?.length===1){
      setCompany(String(companies.data[0].id));
      setDetails(old=>({...old,cost_center:old.cost_center||companies.data[0].cost_center||''}));
    }
  },[companies.data]);
  useEffect(()=>{setUseCredits(false)},[price,exhausted]);
  function changeDates(start,end){
    if(Object.keys(items).length&&!window.confirm(t('Changing the dates clears your selected expenses and edits. Continue?')))return;
    setPeriodStart(start);setPeriodEnd(end);
  }
  const sourceQuery=offsetValue=>'/expenses/sources/tree?'+new URLSearchParams({offset:String(offsetValue),...(periodStart?{from_date:periodStart}:{}),...(periodEnd?{to_date:periodEnd}:{})});
  useEffect(()=>{let active=true;setLoading(true);setError('');setItems({});setOnlySelected(false);setGroups([]);setOffset(0);setHasMore(false);
    if(periodStart&&periodEnd&&periodEnd<periodStart){setError(t('End date must be on or after start date.'));setLoading(false);return()=>{active=false}}
    request(sourceQuery(0)).then(data=>{if(active){setGroups(data.rows);setOffset(30);setHasMore(data.has_more)}}).catch(e=>active&&setError(e.message)).finally(()=>active&&setLoading(false));return()=>{active=false}},[periodStart,periodEnd,retry]);
  const chosen=Object.values(items);
  const review=reviewExpenses(chosen,groups,details);
  const sourceCurrencies=[...new Set(groups.flatMap(g=>[g.receipt,...g.bills]).filter(s=>s&&items[s.kind+':'+s.source_id]).map(s=>s.currency))];
  const fxSignature=JSON.stringify([sourceCurrencies.slice().sort(),reportCurrency,fxProvider,overrides]);
  useEffect(()=>{fxRevision.current++;setFxPreviews({});setFxError('');setFxLoading(false);return()=>{fxRevision.current++}},[fxSignature]);
  async function previewRates(){
    const id=++fxRevision.current;setFxError('');setFxLoading(true);setFxPreviews({});
    try{
      const results=await Promise.all(sourceCurrencies.filter(c=>c!==reportCurrency).map(async currency=>{
        const query=new URLSearchParams({base:currency,target:reportCurrency,amount:'1',provider:fxProvider,...(overrides[currency]?{manual_rate:overrides[currency]}:{})});
        const quote=await request('/fx/quote?'+query);
        if(!Number.isFinite(Number(quote.rate))||Number(quote.rate)<=0)throw Error(t('Exchange rate unavailable.'));
        return [currency,quote];
      }));
      if(id===fxRevision.current)setFxPreviews(Object.fromEntries(results));
    }catch(error){if(id===fxRevision.current)setFxError(error.message)}
    finally{if(id===fxRevision.current)setFxLoading(false)}
  }
  const estimateReady=Boolean(review.rows?.length)&&review.rows.every(row=>row.currency===reportCurrency||fxPreviews[row.currency]);
  const estimate=estimateReady?review.rows.reduce((sum,row)=>sum+Math.round(row.total*(row.currency===reportCurrency?1:Number(fxPreviews[row.currency].rate))),0):null;
  const displayedGroups=onlySelected?groups.filter(group=>chosen.some(item=>item.case_id===group.case_id)):groups;
  const tripOptions=(Array.isArray(trips.data)?trips.data:[]).filter(p=>p.company_id===Number(company));
  const selectedTrip=tripOptions.find(p=>p.id===Number(trip));
  const requiredFields=selectedTrip?.required_fields||['purpose'];
  function update(key,patch){setItems(old=>({...old,[key]:{...old[key],...patch}}))}
  function entry(s){return {kind:s.kind,source_id:s.source_id,case_id:s.case_id,category:'other',claimed_amount:s.available_amount,vat_amount:'0',paid_by:'employee',expense_date:s.date,business_reason:'',invoice_number:'',notes:''}}
  function toggle(s){if(!s.eligible)return;const key=s.kind+':'+s.source_id;setItems(old=>{const next={...old};if(next[key]){delete next[key];return next}for(const selected of Object.keys(next))if(next[selected].case_id===s.case_id)delete next[selected];next[key]=entry(s);return next})}
  async function loadMore(){if(loading||!hasMore)return;setError('');setLoading(true);try{const data=await request(sourceQuery(offset));setGroups(old=>[...old,...data.rows]);setOffset(offset+30);setHasMore(data.has_more)}catch(e){setError(e.message)}finally{setLoading(false)}}
  async function selectAll(kind){if(loading)return;
    if(chosen.some(i=>i.kind!==kind)&&!window.confirm(t('Replace existing selections for matching receipts?')))return;setError('');setLoading(true);try{let all=[...groups],nextOffset=offset,more=hasMore;while(more){const data=await request(sourceQuery(nextOffset));all.push(...data.rows);nextOffset+=30;more=data.has_more}setGroups(all);setOffset(nextOffset);setHasMore(false);setItems(old=>{const next={...old};for(const group of all){const candidate=kind==='receipt'?group.receipt:group.bills.find(b=>b.eligible);if(!candidate?.eligible)continue;const key=candidate.kind+':'+candidate.source_id;if(next[key])continue;if(Object.keys(next).length>=1000&&!Object.values(next).some(i=>i.case_id===group.case_id))continue;for(const selected of Object.keys(next))if(next[selected].case_id===group.case_id)delete next[selected];next[key]=entry(candidate)}return next})}catch(e){setError(e.message)}finally{setLoading(false)}}
  async function generate(){
    if(submitting.current||review.error||!selectedCompany)return;
    submitting.current=true;setBusy(true);setSaveError('');try{const result=await send('/expenses/reports',{company_id:Number(company),trip_profile_id:trip?Number(trip):null,title,details,report_currency:reportCurrency,fx_settings:{provider:fxProvider,overrides:Object.fromEntries(Object.entries(overrides).filter(([k,v])=>sourceCurrencies.includes(k)&&k!==reportCurrency&&v))},items:chosen.map(({case_id,...item})=>({...item,vat_amount:item.vat_amount||'0'}))},'POST',{headers:{'X-Pruvs-Use-Credits':exhausted&&useCredits&&canSpend?'true':'false'}});nav('/expenses/'+result.id,{replace:true});Promise.resolve().then(()=>refreshMembership?.()).catch(()=>{})}catch(e){if(e.status===402&&e.code==='subscription_limit'){nav(e.detail?.membership_url||'/account?limit=expense_report#membership');return;}setSaveError(t(e.message))}finally{submitting.current=false;setBusy(false)}}
  function sourceRow(s,label){const key=s.kind+':'+s.source_id;return <div key={key} className="expense-source"><Check checked={!!items[key]} onChange={()=>toggle(s)} disabled={!s.eligible||busy||loading||(!items[key]&&chosen.length>=1000&&!chosen.some(i=>i.case_id===s.case_id))} label={<><strong>{t(label)}</strong> · {money(s.available_amount,s.currency)}<small>{s.date}{s.kind==='bill'&&s.split_status?' · '+t(s.split_status):''}{!s.eligible&&<> · {t(s.reason)}</>}</small></>}/>{items[key]&&<div className="expense-fields">{review.key===key&&<p className="expense-warning" role="alert">{t(review.error)}</p>}<div className="form-grid"><Field label={t('Category')}><select value={items[key].category} onChange={e=>update(key,{category:e.target.value})}>{Object.entries(categories).map(([v,label])=><option key={v} value={v}>{t(label)}</option>)}</select></Field><Field label={t('Expense date')} type="date" value={items[key].expense_date} onChange={e=>update(key,{expense_date:e.target.value})}/><Field label={t('Claim amount')+' · '+s.currency} type="number" min="0.01" max={s.available_amount} step="0.01" value={items[key].claimed_amount} onChange={e=>update(key,{claimed_amount:e.target.value})}/><Field label={t('VAT included (enter manually)')} type="number" min="0" max={items[key].claimed_amount} step="0.01" value={items[key].vat_amount} onChange={e=>update(key,{vat_amount:e.target.value})}/><Field label={t('Paid by')}><select value={items[key].paid_by} onChange={e=>update(key,{paid_by:e.target.value})}><option value="employee">{t('Me / employee')}</option><option value="company">{t('Company')}</option></select></Field><Field label={t('Invoice / receipt reference')} maxLength={120} value={items[key].invoice_number} onChange={e=>update(key,{invoice_number:e.target.value})}/></div><Field label={t('Business reason for this cost')} maxLength={500} value={items[key].business_reason} onChange={e=>update(key,{business_reason:e.target.value})}/><Field label={t('Notes / allocation details')} maxLength={500} value={items[key].notes} onChange={e=>update(key,{notes:e.target.value})}/><Link to={s.source_url} target="_blank">{t('Review source')}</Link></div>}</div>}
  if(companies.loading||trips.loading)return <Spinner/>;
  if(companies.error||trips.error)return <Panel><Message error={companies.error||trips.error}/><button onClick={()=>{companies.reload();trips.reload()}}>{t('Retry')}</button></Panel>;
  const missing=!company?'Select a company':!title.trim()?'Enter a report title.':requiredFields.some(k=>!String(details[k]||'').trim())?'Complete the required trip fields.':!chosen.length?'Select at least one expense.':review.error;
  const createCompany=<CompanyProfiles inline onUpdated={async saved=>{
    await companies.reload();setCompany(String(saved.id));setTrip('');
    setDetails(old=>({...old,cost_center:saved.cost_center||''}));setAddingCompany(false);
  }}/>;
  if(!companies.data?.length)return <><Title title={t('Prepare your report')}/>{createCompany}</>;
  return <><Title eyebrow={t("NEW EXPENSE" )} title={t('Prepare your report')}/><Panel title={t('1. Company and trip')}>
    {<Field label={t('Company profile')}><select value={company} onChange={e=>{setCompany(e.target.value);setTrip('');const p=companies.data.find(x=>x.id===Number(e.target.value));setDetails({...initialDetails,cost_center:p?.cost_center||''})}}><option value="">{t('Select a company')}</option>{companies.data.map(p=><option key={p.id} value={p.id}>{p.name}{p.tax_id?' · '+p.tax_id:''}</option>)}</select></Field>}
    {selectedCompany?.logo_data&&<CompanyMark company={selectedCompany}/>}
    <button type="button" aria-expanded={addingCompany} onClick={()=>setAddingCompany(v=>!v)}>{t(addingCompany?'Cancel':'Add company')}</button>{addingCompany&&createCompany}
    <Field label={t('Company trip profile')}><select value={trip} disabled={!company} onChange={e=>{setTrip(e.target.value);const p=tripOptions.find(x=>x.id===Number(e.target.value));const companyRow=companies.data?.find(x=>x.id===Number(company));setDetails({...initialDetails,cost_center:companyRow?.cost_center||'',...Object.fromEntries(Object.entries(p?.defaults||{}).filter(([key])=>p.enabled_fields.includes(key)))})}}><option value="">{t('Enter trip details manually')}</option>{tripOptions.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</select></Field>
    <div className="row wrap"><Link to="/account/companies">{t('Manage company profiles and trip templates')}</Link><button ref={tripButton} type="button" disabled={!company} onClick={()=>setShowTripEditor(true)}>{t('Create or edit trip profile here')}</button></div><div className="form-grid">{Object.entries(detailLabels).filter(([key])=>requiredFields.includes(key)||key==='purpose').map(([key,label])=><Field key={key} label={t(label)} type={key.endsWith('_date')?'date':key==='advance_amount'?'number':'text'} step={key==='advance_amount'?'0.01':undefined} min={key==='advance_amount'?'0':undefined} maxLength={({other_notes:1000,advance_currency:3,origin:180,destination:180,project:150,cost_center:120,approver:150,purpose:500})[key]||300} required={requiredFields.includes(key)} value={details[key]||''} onChange={e=>setDetails({...details,[key]:key==='advance_currency'?e.target.value.toUpperCase():e.target.value})}/>)}</div><details className="extra-fields"><summary>{t('Optional trip details')}</summary><div className="form-grid">{Object.entries(detailLabels).filter(([key])=>key!=='purpose'&&!requiredFields.includes(key)&&(!selectedTrip||selectedTrip.enabled_fields.includes(key))).map(([key,label])=><Field key={key} label={t(label)} type={key.endsWith('_date')?'date':key==='advance_amount'?'number':'text'} step={key==='advance_amount'?'0.01':undefined} min={key==='advance_amount'?'0':undefined} maxLength={({other_notes:1000,advance_currency:3,origin:180,destination:180,project:150,cost_center:120,approver:150,purpose:500})[key]||300} required={requiredFields.includes(key)} value={details[key]||''} onChange={e=>setDetails({...details,[key]:key==='advance_currency'?e.target.value.toUpperCase():e.target.value})}/>)}</div></details><Field label={t('Report title')} required maxLength={180} value={title} onChange={e=>setTitle(e.target.value)} /></Panel>{showTripEditor&&<TripProfilesDialog key={company} companies={companies.data||[]} defaultCompanyId={Number(company)} onUpdated={trips.reload} onClose={()=>setShowTripEditor(false)} returnFocusTo={tripButton}/>}
    <Panel title={t('2. Choose receipts and split shares')}><p className="muted">{t('Choose the receipt or your share. A new choice replaces the previous one.')}</p><div className="row wrap"><Field label={t('From date')} type="date" value={periodStart} disabled={loading||busy} onChange={e=>changeDates(e.target.value,periodEnd)}/><Field label={t('To date')} type="date" value={periodEnd} disabled={loading||busy} onChange={e=>changeDates(periodStart,e.target.value)}/><button disabled={loading||busy||(!periodStart&&!periodEnd)} onClick={()=>changeDates('','')}>{t('Clear dates')}</button></div><p className="muted">{t('The date filter applies to displayed sources and Select all. Changing the period clears your selections.')}</p><div className="row wrap"><button disabled={loading||busy||!!(periodStart&&periodEnd&&periodEnd<periodStart)} onClick={()=>selectAll('receipt')}>{t('Select all owned receipts')}</button><button disabled={loading||busy||!!(periodStart&&periodEnd&&periodEnd<periodStart)} onClick={()=>selectAll('bill')}>{t('Select all my settled split shares')}</button><button type="button" disabled={busy||loading||!chosen.length} onClick={()=>{if(window.confirm(t('Clear all selected expenses?'))){setItems({});setOnlySelected(false)}}}>{t('Clear selection')}</button><button type="button" aria-pressed={onlySelected} disabled={loading||busy} onClick={()=>setOnlySelected(x=>!x)}>{t(onlySelected?'Show all sources':'Show selected only')} · {chosen.length}</button></div><div className="expense-tree">
      {error&&<Message error={error}/>}
      {error&&!groups.length&&!(periodStart&&periodEnd&&periodEnd<periodStart)&&<button onClick={()=>setRetry(v=>v+1)}>{t('Retry')}</button>}
      {chosen.length>=1000&&<p role="status">{t('Limit reached. Create a separate report for additional expenses.')}</p>}{displayedGroups.map(group=><div className="expense-branch" key={group.case_id}><h3>{group.title}</h3>{group.receipt?sourceRow(group.receipt,'Entire receipt'):<small>{t('Shared receipt')}</small>}{group.bills.length>0&&<div className="expense-children"><strong>{t('Split bills')}</strong>{group.bills.map(b=>sourceRow(b,'My split share'))}</div>}</div>)}</div>{loading&&<Spinner/>}{hasMore&&!onlySelected&&<button disabled={loading||busy} onClick={loadMore}>{t('Load more receipts')}</button>}{!displayedGroups.length&&!loading&&!error&&<Empty>{t('No eligible bills or receipts yet.')}</Empty>}</Panel>
    <Panel title={t('3. Review and generate')}>
      <div className="expense-review">
        <header><CompanyMark company={selectedCompany}/><strong>{chosen.length} {t('selected expenses')}</strong></header>
        {review.rows?.map(({currency,total,employee,advance,vat})=><dl key={currency}>
          {[[t('Expense total'),total],[t('VAT included'),vat],[t('Company paid'),total-employee],
            [t('Employee paid'),employee],[t('Company advance'),advance],
            [t(advance>employee?'Return to company':'Reimbursement balance'),Math.abs(employee-advance)]]
            .map(([label,value],index)=><div className={index===5&&advance>employee?'return-balance':''} key={label}>
              <dt>{label}</dt><dd>{money(value/100,currency)}</dd>
            </div>)}
        </dl>)}
        {missing&&<p role="status" className="expense-warning">{t(missing)}</p>}
      </div>
      {usage&&<div className="usage-at-capture">
        <strong>{t("Expense reports:")} {usage.used}/{usage.allowance} {t("this month")}</strong>
        {exhausted&&(canSpend?<label><input type="checkbox" checked={useCredits} onChange={e=>setUseCredits(e.target.checked)}/>
          {t('Spend credits for this report')} · {price} PC ({membership.credits} {t('PC available)')}</label>:
          <Link to="/subscription">{t('Monthly allowance used. View plans and credits.')}</Link>)}
      </div>}
      <button onClick={()=>{setFxOpen(true);setFxError('')}}>{t('Currency setup')}</button>{estimate!==null&&<p role="status"><strong>{t('Estimated converted total')}: {money(estimate/100,reportCurrency)}</strong><small> · {t('Preview only; final rates are recorded when generating the report.')}</small></p>}<p className="muted">{fxProvider.toUpperCase()} · {reportCurrency} · {sourceCurrencies.filter(k=>k!==reportCurrency&&overrides[k]).length} {t('manual rates')}</p><p className="muted">{t('Original claim amounts remain unchanged. The report saves each reference rate and its date or manual status.')}</p>{saveError&&<Message error={saveError}/>}<button className="primary" disabled={busy||loading||!!missing||addingCompany||!!(exhausted&&(!useCredits||!canSpend))} onClick={generate}>{busy?t('Generating…'):t('Generate expense report')}</button></Panel>{fxOpen&&<div className="currency-dialog-backdrop" onClick={()=>setFxOpen(false)}><section className="currency-dialog" role="dialog" aria-modal="true" aria-label={t('Currency setup')} onClick={e=>e.stopPropagation()}><h2>{t('Currency setup')}</h2><div className="form-grid"><Field label={t('Reference source')}><select value={fxProvider} onChange={e=>{setFxProvider(e.target.value);setFxPreviews({})}}><option value="bnr">{t("BNR")}</option><option value="ecb">{t("ECB")}</option></select></Field><Field label={t('Reference total currency')}><select value={reportCurrency} onChange={e=>{setReportCurrency(e.target.value);setOverrides({});setFxPreviews({})}}>{[...new Set(['RON',...Object.keys(config?.currencies||{}),...sourceCurrencies])].map(code=><option key={code} value={code}>{code}</option>)}</select></Field></div>{sourceCurrencies.filter(c=>c!==reportCurrency).map(currency=><div className="expense-rate" key={currency}><Field label={`1 ${currency} = ${reportCurrency} · ${t('Manual rate (optional)')}`} type="number" min="0.00000001" step="any" value={overrides[currency]||''} onChange={e=>{setOverrides({...overrides,[currency]:e.target.value});setFxPreviews({})}}/><small>{fxPreviews[currency]&&`${fxPreviews[currency].rate} ${reportCurrency} · ${fxPreviews[currency].manual?t('Manual rate'):`${fxProvider.toUpperCase()} ${fxPreviews[currency].date}`}`}</small></div>)}<p className="muted">{t('A manual rate is identified as manual in the report and is never presented as a published BNR or ECB rate.')}</p>{fxError&&<Message error={fxError}/>}<div className="row wrap">{estimate!==null&&<p><strong>{t('Estimated converted total')}: {money(estimate/100,reportCurrency)}</strong></p>}<button disabled={fxLoading||!sourceCurrencies.length} onClick={previewRates}>{t(fxLoading?'Loading rates…':'Preview rates')}</button><button className="primary" onClick={()=>setFxOpen(false)}>{t('Done')}</button></div></section></div>}</>
}
function csv(rows){return '\uFEFF'+rows.map(row=>row.map(v=>{const text=String(v??'');const safe=/^[\s]*[=+@-]/.test(text)?"'"+text:text;return '"'+safe.replaceAll('"','""')+'"'}).join(',')).join('\r\n')}
export function ExpenseView(){
  const {id}=useParams();const report=useLoad(()=>request('/expenses/reports/'+id),[id]);const r=report.data;
  const [pdfReady,setPdfReady]=useState(false);
  const [pdfBusy,setPdfBusy]=useState(false),[pdfError,setPdfError]=useState('');
  async function downloadPdf(){setPdfReady(false);setPdfBusy(true);setPdfError('');try{
    const response=await fetch('/api/v1/expenses/reports/'+id+'/pdf',{credentials:'same-origin',cache:'no-store',headers:headers()});
    if(!response.ok){const error=await response.json().catch(()=>({}));throw new Error(error.detail||t('Could not generate expense PDF.'))}
    const blob=await response.blob();const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download='pruvs-expense-'+id+'.pdf';a.click();setPdfReady(true);setTimeout(()=>URL.revokeObjectURL(url),60000);
  }catch(error){setPdfError(error.message)}finally{setPdfBusy(false)}}
  function download(){const headings=['Date','Source type','Category','Merchant','Reference','Business reason','Claim amount','Currency','Reference amount','Reference currency','Reference rate','Rate source','Rate date','VAT entered','Paid by','Source','Notes','Company','Report ID'];const rows=r.items.map(i=>[i.expense_date,t(i.kind==='bill'?'Personal split share':'Receipt'),t(categories[i.category]||i.category),i.merchant,i.invoice_number,i.business_reason,i.claimed_amount,i.currency,i.converted_amount||'',r.reference_conversion?.currency||'',i.fx_rate||'',i.fx_manual?'Manual':(i.fx_provider||r.reference_conversion?.provider||'ECB').toUpperCase(),i.fx_date||'',i.vat_amount,t(i.paid_by==='company'?'Company':'Employee'),i.source_url,i.notes,r.company.name,r.id]);const blob=new Blob([csv([headings.map(t),...rows])],{type:'text/csv;charset=utf-8'});const url=URL.createObjectURL(blob);const a=document.createElement('a');a.href=url;a.download='pruvs-expense-'+r.id+'.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}
  if(report.loading)return <Spinner/>;if(report.error)return <Message error={report.error}/>;if(!r)return null;
  const travel=Object.entries(detailLabels).filter(([key])=>!['purpose','origin','destination','departure_date','return_date','project','cost_center','approver','advance_amount','advance_currency'].includes(key)&&r.details[key]);
  return <div className="expense-print">{r.company.logo_data&&<img className="report-logo" alt={t("Company logo")} src={r.company.logo_data}/>}<Title eyebrow={t("EXPENSE REPORT" )} title={r.title} action={<div className="row no-print"><button disabled={pdfBusy} onClick={downloadPdf}>{t(pdfBusy?'Preparing PDF…':'Download PDF with scans')}</button><button onClick={()=>window.print()}>{t('Print summary')}</button><button onClick={download}>{t('Export CSV')}</button></div>}>#{r.id} · {new Date(r.created_at+'Z').toLocaleDateString(document.documentElement.lang||undefined)}{r.trip_profile?' · '+r.trip_profile:''}</Title>{pdfBusy&&<div className="pdf-assembly no-print" role="status"><Mark kind="report"/>{t('Preparing PDF…')}</div>}{pdfReady&&<div className="no-print"><Message>{t('PDF ready')}</Message></div>}{pdfError&&<Message error={pdfError}/>}
    <div className="report-balances no-print">{Object.entries(r.totals||{}).map(([currency,total])=><section key={currency}>
      <small>{t('Expense total')}</small><strong>{money(total,currency)}</strong>
      {<span>{t(Number(r.reimbursement?.[currency])<0?'Return to company':'Reimbursement balance')} · {money(Math.abs(Number(r.reimbursement?.[currency]||0)),currency)}</span>}
    </section>)}</div>
    <div className="two-column">
      <Panel title={t('Company')}>
        <strong>{r.company.name}</strong>
        {(r.company.address||r.company.country)&&<p>{[r.company.address,r.company.country].filter(Boolean).join(', ')}</p>}
        {[['tax_id','Tax ID'],['vat_number','VAT number'],['registration_number','Registration number'],['department','Department']].map(([key,label])=>r.company[key]&&<small key={key}>{t(label)} · {r.company[key]}</small>)}
      </Panel>
      <Panel title={t('Employee and assignment')}>
        <strong>{r.employee}</strong><p>{r.details.purpose}</p>
        <small>{[r.details.origin,r.details.destination].filter(Boolean).join(' → ')}</small>
        <small>{[r.details.departure_date,r.details.return_date].filter(Boolean).join(' – ')}</small>
        {['project','cost_center','approver'].map(key=>r.details[key]&&<small key={key}>{t(detailLabels[key])} · {r.details[key]}</small>)}
      </Panel>
    </div>
    {!!travel.length&&<Panel title={t('Travel and business details')}><div className="form-grid">{travel.map(([key,label])=><p key={key}><strong>{t(label)}</strong><br/>{r.details[key]}</p>)}</div></Panel>}
    <Panel title={t('Itemized expenses')}>
      <div className="claim-list no-print">{r.items.map((i,n)=><details key={n}>
        <summary>{i.merchant} · {money(i.claimed_amount,i.currency)}</summary>
        <p>{i.expense_date} · {t(categories[i.category]||i.category)} · {t(i.kind==='bill'?'Personal split share':'Receipt')}</p>
        <p>{i.invoice_number||i.filename} · {[i.business_reason,i.notes].filter(Boolean).join(' · ')}</p>
        <p>{t('VAT entered')} · {money(i.vat_amount,i.currency)} · {t(i.paid_by==='employee'?'Employee':'Company')}</p>
        <Link to={i.source_url}>{t('View source')}</Link>
      </details>)}</div><div className="table-scroll"><table><thead><tr>{['Date','Source type','Category','Supplier / source','Receipt / invoice','Business reason','Claim','VAT entered','Paid by'].map(h=><th key={h}>{t(h)}</th>)}</tr></thead><tbody>{r.items.map((i,n)=><tr key={n}><td>{i.expense_date}</td><td>{t(i.kind==='bill'?'Personal split share':'Receipt')}</td><td>{t(categories[i.category]||i.category)}</td><td>{i.merchant}<small className="no-print"><Link to={i.source_url}>{t('View source')}</Link></small></td><td>{i.invoice_number||i.filename||'—'}</td><td>{[i.business_reason,i.notes].filter(Boolean).join(' · ')||'—'}</td><td>{money(i.claimed_amount,i.currency)}</td><td>{money(i.vat_amount,i.currency)}</td><td>{t(i.paid_by==='employee'?'Employee':'Company')}</td></tr>)}</tbody></table></div></Panel>
    {r.reference_conversion&&Object.keys(r.totals).some(c=>c!==r.reference_conversion.currency)&&<Panel title={t('Reference currency conversion')}><strong>{money(r.reference_conversion.total,r.reference_conversion.currency)}</strong><p className="muted">{t('Indicative reference at report creation; the original claim amounts remain authoritative.')} {r.reference_conversion.provider?.toUpperCase()||'ECB'} {r.reference_conversion.manual&&t('Includes manual rates.')} {r.reference_conversion.date||''}</p>{r.reference_conversion.source_url&&<a href={r.reference_conversion.source_url} target="_blank" rel="noreferrer">{t('Reference source')}</a>}<div>{r.items.filter(i=>i.fx_rate&&i.currency!==r.reference_conversion.currency).map((i,n)=><small key={n}>{i.expense_date} · {money(i.claimed_amount,i.currency)} → {money(i.converted_amount,r.reference_conversion.currency)} · 1 {i.currency} = {i.fx_rate} {r.reference_conversion.currency} ({i.fx_manual?t('Manual rate'):((i.fx_provider||'ecb').toUpperCase()+' '+(i.fx_date||''))})<br/></small>)}</div></Panel>}
    <Panel title={t('Totals by currency')}><div className="table-scroll"><table><thead><tr>{['Currency','Expense total','Employee paid','Company advance','Reimbursement balance'].map(h=><th key={h}>{t(h)}</th>)}</tr></thead><tbody>{Object.entries(r.totals).map(([currency,total])=><tr key={currency}><td>{currency}</td><td>{money(total,currency)}</td><td>{money(r.employee_paid[currency]||0,currency)}</td><td>{r.details.advance_currency===currency?money(r.details.advance_amount,currency):'—'}</td><td>{money(r.reimbursement[currency]||0,currency)}</td></tr>)}</tbody></table></div><p className="muted">{t('Prepared from saved Pruvs data and your entries. Check original receipts, company policy, VAT treatment, and required signatures before submission.')}</p><div className="signatures"><span>{t('Prepared by')} ____________________</span><span>{t('Approved by')} ____________________</span><span>{t('Date')} ____________________</span></div></Panel>
    <a className="report-brand" href="https://pruvs.io/" target="_blank" rel="noopener noreferrer" aria-label={t('Open Pruvs Core')}>
      <span>Powered by Pruvs<img src="/static/pruvs-logo.png" alt="Pruvs"/></span>
      <QRCodeSVG value="https://pruvs.io/" level="M" marginSize={4} size={104} title={t('Open Pruvs Core')}/>
    </a>
  </div>
}
