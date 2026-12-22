import {PdfContext} from './PdfQueue';
import {editableClaim,selectedGroups,sourceKey,suggestion} from './expenseEditor';
import {createPortal} from 'react-dom';
import {Mark} from './Motion';
import {QRCodeSVG} from 'qrcode.react';
import CompanyProfiles,{CompanyMark} from './CompanyProfiles';
import {billPeriod,previewAmounts} from './expenseDates';
import {reviewExpenses} from './expenseReview';
import { t as translate, getLanguage } from './i18n';
import { bulkSelection, expenseCsv, saveExpense } from './expenseTools';
import './expenseReport.css';
import ExpensePictures,{FreeReceiptNotice,ManualPhoto} from './ExpensePictures';

import {FileText} from 'lucide-react';
import React, { useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useParams, useLocation } from 'react-router-dom';
import { request, send, money, headers } from './api';
import { Title, Panel, Field, Check, Message, Spinner, Empty, useLoad, useApp } from './common';
import {initialDetails,detailLabels} from './expenseFields';
import {TripProfilesDialog} from './TripProfiles';

const ro={
  'Complete the required trip fields.':'Completează câmpurile obligatorii ale deplasării.',
  'Enter a report title.':'Introdu titlul decontului.',
  'Choose an expense date.':'Alege data cheltuielii.',
  'Enter a positive claim within the available amount.':'Introdu o sumă pozitivă, în limita sumei disponibile.',
  'VAT cannot exceed the claim. Use up to two decimals.':'TVA nu poate depăși suma decontată. Folosește cel mult două zecimale.',
  'Return date must follow departure date.':'Data întoarcerii nu poate fi anterioară plecării.',
  'Check the advance amount.':'Verifică valoarea avansului.',
  'Advance currency must match an employee-paid expense currency.':'Alege moneda unei cheltuieli plătite de angajat.',
  'The expense date is in the future. Correct it or choose a fixed exchange rate date.':'Data cheltuielii este în viitor. Corecteaz-o sau alege o dată fixă pentru cursul valutar.',
  'Use trip dates':'Folosește perioada deplasării',
  'Each expense date':'Data fiecărei cheltuieli',
  'One date for all expenses':'O singură dată pentru toate cheltuielile',
  'Exchange rate date':'Data cursului valutar',
  'Select a rate date':'Alege data cursului',
  'Choose a valid exchange rate date no later than today.':'Alege o dată validă pentru curs, cel târziu astăzi.',
  'Historical rates unavailable. Choose another date, source or manual rate.':'Cursurile istorice nu sunt disponibile. Alege altă dată, altă sursă sau introdu un curs manual.',
  'Rates follow the editable Expense date on each selected receipt or split share.':'Cursul se stabilește după data cheltuielii, pe care o poți modifica pentru fiecare bon sau cotă din notă.',
  'If no rate was published that day, the last published rate from the previous seven days is used.':'Dacă în ziua respectivă nu s-a publicat un curs, se folosește ultimul curs publicat în cele șapte zile anterioare.',
  'Published':'Publicat',
  'The bill filter follows the trip dates. You can change it without changing the trip.':'Filtrul pentru bonuri preia perioada deplasării. Îl poți modifica fără a schimba deplasarea.',
  'Custom bill period':'Perioadă personalizată pentru bonuri',
  'Review the Expense date on each selected receipt before converting.':'Verifică data cheltuielii pentru fiecare bon selectat înainte de conversie.',
  'Manual rates apply to all dates for that currency.':'Cursurile manuale se aplică tuturor datelor pentru moneda respectivă.',

  'Add a logo in the company profile before generating the report.':'Adaugă sigla în profilul companiei înainte de a genera decontul.',
  'No logo was saved with this report.':'Acest decont a fost salvat fără siglă.',
  'Company logo':'Sigla companiei','Download PDF with scans':'Descarcă PDF cu documente',
  'Print summary':'Tipărește rezumatul','Export CSV':'Exportă CSV','PDF ready':'PDF pregătit',
  'Preparing PDF…':'Se pregătește PDF-ul…','Could not generate expense PDF.':'Nu s-a putut genera decontul PDF.',
  'Could not save the report.':'Nu s-a putut salva decontul.',
  'EXPENSE REPORT':'DECONT DE CHELTUIELI','Report ID':'Număr decont','Source type':'Tip document',
  'Claim amount':'Sumă solicitată','Currency':'Monedă','Date':'Data','Category':'Categorie',
  'Merchant':'Furnizor','Reference':'Referință','Business reason':'Justificare','Reference amount':'Sumă de referință',
  'Reference currency':'Monedă de referință','Reference rate':'Curs de referință','Rate source':'Sursă curs',
  'Rate date':'Data cursului','VAT entered':'TVA introdusă','Paid by':'Plătitor','Source':'Document',
  'Notes':'Observații','Company':'Companie','Employee':'Angajat','Report title':'Titlu decont',
  'Project / client':'Proiect / client','Cost center':'Centru de cost','Business purpose':'Scopul deplasării',
  'Manager / approver':'Responsabil aprobare','Manual rate':'Curs manual','Receipt':'Bon','Personal split share':'Cotă individuală',
  'Search report titles':'Caută după titlul decontului',
  'Older reports':'Deconturi mai vechi',
  'Newer reports':'Deconturi mai noi',
  'No matching reports.':'Niciun decont găsit.',
  'Download summary PDF':'Descarcă rezumatul PDF',
  'Search loaded receipts':'Caută în bonurile încărcate',
  'No matches in loaded receipts.':'Niciun rezultat în bonurile încărcate.',
  'Select at least one expense.':'Selectează cel puțin o cheltuială.',
  'Retry after checking your reports for an existing copy.':'Verifică dacă decontul a fost salvat înainte de a reîncerca.',
  'Balance':'Sold',
  'Previous expenses':'Cheltuieli anterioare',
  'Next expenses':'Cheltuieli următoare',
  'Check the expense date.':'Verifică data cheltuielii.',
  'Refresh your sources. A receipt can only be claimed once in a report.':'Reîncarcă sursele. Un bon poate apărea o singură dată într-un decont.',
  'Select a reference currency for the advance.':'Selectează moneda avansului.',
  'A selected expense was removed. Refresh your selection.':'O cheltuială selectată a fost eliminată. Actualizează selecția.',
  'Review the highlighted expense':'Verifică cheltuiala evidențiată',
  'Replace your edits for this receipt?':'Înlocuiești modificările pentru acest bon?',
  'Changing the profile resets the trip details. Continue?':'Schimbarea profilului resetează detaliile deplasării. Continui?',
  'Check the manual exchange rate.':'Verifică rata de schimb introdusă manual.',
  'Check the selected trip profile.':'Verifică profilul de deplasare selectat.',
  'No expenses selected.':'Nu ai selectat cheltuieli.',
  'Review the dates. Receipt dates default to the scan date and split shares use the settlement or creation date.':'Verifică datele. Bonurile folosesc inițial data scanării, iar cotele individuale folosesc data decontării sau a creării.'
};
const t=value=>getLanguage()==='ro'&&ro[value]||translate(value);

const categories={flight_outbound:'Outbound flight',flight_return:'Return flight',taxi_outbound:'Taxi to destination',taxi_return:'Taxi from destination',ground_transport:'Ground transport',accommodation:'Accommodation',restaurant:'Restaurant / meals',parking:'Parking',tolls:'Tolls',fuel:'Fuel',public_transport:'Public transport',client_meeting:'Client meeting',other:'Other'};

export function Expenses(){
  const [query,setQuery]=useState(''),[term,setTerm]=useState(''),[pages,setPages]=useState([]);
  const before=pages.at(-1);
  useEffect(()=>{
    const timer=setTimeout(()=>{setTerm(query.trim());setPages([])},250);
    return ()=>clearTimeout(timer);
  },[query]);
  const reports=useLoad(()=>{
    const params=new URLSearchParams();
    if(term)params.set('q',term);
    if(before)params.set('before',before);
    return request('/expenses/reports'+(params.size?'?'+params:''));
  },[before,term]);
  return <><Title eyebrow={t("EXPENSES" )} title={t('Expense reports')} action={<div className="row wrap"><Link className="secondary" to="/account/companies">{t('Companies & logos')}</Link><Link className="primary" to="/expenses/new">{t('Create expense report')}</Link></div>}/>
    <Field label={t('Search report titles')} type="search" maxLength={180} value={query} onChange={e=>setQuery(e.target.value)}/>
    {reports.error&&<Message error={reports.error}/>}{reports.loading?<Spinner/>:reports.error?<button onClick={reports.reload}>{t('Retry')}</button>:<Panel title={t('Previous reports')}>{reports.data?.map(r=><Link className="list-row report-row" key={r.id} to={'/expenses/'+r.id}><FileText aria-hidden="true"/><strong className="grow">#{r.id} · {r.title}</strong><small>{new Date(r.created_at+'Z').toLocaleDateString(document.documentElement.lang||undefined)}</small></Link>)}{!reports.data?.length&&<Empty>{t(term||before?'No matching reports.':'No expense reports yet.')}</Empty>}
    <div className="row wrap">
      {before&&<button onClick={()=>setPages(p=>p.slice(0,-1))}>{t('Newer reports')}</button>}
      {reports.data?.length===100&&<button onClick={()=>setPages(p=>[...p,reports.data.at(-1).id])}>{t('Older reports')}</button>}
    </div></Panel>}</>
}

// Files are passed once, in memory, without putting them in browser history or the API payload.
let pendingPhotos=null;
function transferPhotos(userId,id,items,photos){
  const files=new Map(items.filter(i=>photos[i.case_id]).map(i=>[i.case_id,photos[i.case_id]]));
  if(!files.size||!userId)return;
  const handoff={scope:userId+'/'+id,files};
  pendingPhotos=handoff;
  setTimeout(()=>{if(pendingPhotos===handoff)pendingPhotos=null},60000);
}

export function ExpenseNew({initial,localFiles={},onCancel,onSaved}){
  const ro=getLanguage()==='ro';
  const edit=!!initial;
  const fx=initial?.reference_conversion;
  const [step,setStep]=useState(0);
  const [attempted,setAttempted]=useState(edit);
  const top=useRef(null);
  const touch=useRef(null);
  const cache=useRef(new Map((initial?.items||[]).map(i=>[sourceKey(i),i])));
  const steps=ro?['Deplasare','Bonuri','Verificare']:['Trip','Receipts','Review'];
  function go(index){
    setProblem(null);setStep(index);
    top.current?.scrollIntoView?.({block:'start'});
  }
  function example(key,accept){
    const value=suggestion(key,ro,details);
    if(!value)return {};
    function use(e){if(!e.currentTarget.value)accept(value)}
    return {placeholder:value,className:'expense-example',
      onKeyDown:e=>{if(e.key==='Tab'&&!e.shiftKey&&!e.ctrlKey&&!e.altKey&&!e.nativeEvent.isComposing)use(e)},
      onDoubleClick:use,
      onTouchEnd:e=>{
        const now=Date.now();
        if(touch.current?.node===e.currentTarget&&now-touch.current.time<400){use(e);touch.current=null}
        else touch.current={node:e.currentTarget,time:now};
      }};
  }
  const nav=useNavigate(),{user,config,membership,refreshMembership}=useApp()||{};
  const companies=useLoad(()=>request('/expenses/companies'),[]);
  const trips=useLoad(()=>request('/expenses/trip-profiles'),[]);
  const [groups,setGroups]=useState([]),[offset,setOffset]=useState(0),[hasMore,setHasMore]=useState(true),[loading,setLoading]=useState(true);
  const [company,setCompany]=useState(String(initial?.company.id||'')),[trip,setTrip]=useState(String(initial?.trip_profile_id||'')),[title,setTitle]=useState(initial?.title||''),[details,setDetails]=useState(()=>({...initialDetails,...initial?.details})),[items,setItems]=useState(()=>Object.fromEntries((initial?.items||[]).map(i=>[sourceKey(i),editableClaim(i)]))),[reportCurrency,setReportCurrency]=useState(fx?.currency||'RON'),[fxProvider,setFxProvider]=useState(fx?.provider?.toLowerCase()==='ecb'?'ecb':'bnr'),[fxOpen,setFxOpen]=useState(false),[overrides,setOverrides]=useState(fx?.overrides||{}),[fxPreviews,setFxPreviews]=useState({}),[fxError,setFxError]=useState('');
  const [page,setPage]=useState(0);
  const [search,setSearch]=useState('');
  const [preview,setPreview]=useState(null);
  const fxRevision=useRef(0);
  const [fxLoading,setFxLoading]=useState(false);
  const [onlySelected,setOnlySelected]=useState(edit);
  const [draftFiles,setDraftFiles]=useState(localFiles);
  function draftPhoto(caseId,file){
    setDraftFiles(old=>({...old,[caseId]:file}));
  }
  const [customPeriod,setCustomPeriod]=useState(null);
  const [periodStart,periodEnd]=billPeriod(details,customPeriod);
  const [rateMode,setRateMode]=useState(fx?.date_mode||'expense');
  const [rateDate,setRateDate]=useState(fx?.rate_date||'');
  const today=new Intl.DateTimeFormat('sv-SE',{timeZone:'Europe/Bucharest'}).format(new Date());
  const invalidDate=rateMode==='fixed'&&(!rateDate||rateDate>today);
  const sourceVersion=useRef(0);
  const [showTripEditor,setShowTripEditor]=useState(false);
  const tripButton=useRef(null);
  const [error,setError]=useState(''),[busy,setBusy]=useState(false),[useCredits,setUseCredits]=useState(false);
  const [addingCompany,setAddingCompany]=useState(false);
  const [saveError,setSaveError]=useState('');
  const [retry,setRetry]=useState(0);
  const submitting=useRef(false);
  const retryKey=useRef(null);
  const usage=membership?.usage?.expense_report;
  const price=usage?.extra_pc??membership?.pc_costs?.expense_report;
  const exhausted=!edit&&usage?.remaining===0;
  const canSpend=Number.isFinite(price)&&price>=0&&(membership?.credits??0)>=price;
  const selectedCompany=companies.data?.find(p=>p.id===Number(company));
  useEffect(()=>{
    if(!company&&companies.data?.length===1){
      setCompany(String(companies.data[0].id));
      setDetails(old=>({...old,cost_center:old.cost_center||companies.data[0].cost_center||''}));
    }
  },[companies.data]);
  useEffect(()=>{setUseCredits(false)},[price,exhausted]);
  function applyDetails(next,reset=false){
    if(reset||next.departure_date!==details.departure_date||next.return_date!==details.return_date)setCustomPeriod(null);
    setDetails(next);
  }
  function changeDates(start,end,follow=false){
    if(start===periodStart&&end===periodEnd){setCustomPeriod(follow?null:[start,end]);return}
    setOnlySelected(false);setCustomPeriod(follow?null:[start,end]);
  }
  useEffect(()=>{
    if(!Object.keys(items).length&&!title.trim()&&!details.purpose)return;
    const warn=event=>{event.preventDefault();event.returnValue=true};
    window.addEventListener('beforeunload',warn);
    return()=>window.removeEventListener('beforeunload',warn);
  },[items,title,details.purpose]);
  const sourceQuery=offsetValue=>'/expenses/sources/tree?'+new URLSearchParams({offset:String(offsetValue),...(periodStart?{from_date:periodStart}:{}),...(periodEnd?{to_date:periodEnd}:{})});
  useEffect(()=>{sourceVersion.current++;let active=true;setLoading(true);setError('');setPage(0);setSearch('');setGroups([]);setOffset(0);setHasMore(false);
    if(periodStart&&periodEnd&&periodEnd<periodStart){setError(t('End date must be on or after start date.'));setLoading(false);return()=>{active=false}}
    request(sourceQuery(0)).then(data=>{if(active){setGroups(data.rows);setOffset(30);setHasMore(data.has_more)}}).catch(e=>active&&setError(e.message)).finally(()=>active&&setLoading(false));return()=>{active=false}},[periodStart,periodEnd,retry]);
  const chosen=Object.values(items);
  const allGroups=React.useMemo(()=>selectedGroups(groups,items,cache.current),[groups,items]);
  const reviewed=React.useMemo(()=>reviewExpenses(Object.values(items),allGroups,details),[items,allGroups,details]);
  const sources=React.useMemo(()=>new Map(allGroups.flatMap(g=>[g.receipt,...g.bills])
    .filter(Boolean).map(s=>[s.kind+':'+s.source_id,s])),[allGroups]);
  const amounts=previewAmounts(items,sources);
  const sourceCurrencies=[...new Set(amounts.map(i=>i.currency).filter(Boolean))];
  const fxSettings={provider:fxProvider,date_mode:rateMode,...(rateMode==='fixed'?{rate_date:rateDate}:{}),overrides:Object.fromEntries(Object.entries(overrides)
    .filter(([k,v])=>sourceCurrencies.includes(k)&&k!==reportCurrency&&v))};
  const futureIndex=rateMode==='expense'?amounts.findIndex(row=>row.currency!==reportCurrency&&!fxSettings.overrides[row.currency]&&row.expense_date>today):-1;
  const review=reviewed.error||futureIndex<0?reviewed:{
    key:Object.keys(items)[futureIndex],
    error:'The expense date is in the future. Correct it or choose a fixed exchange rate date.'
  };
  const invalidRate=Object.entries(fxSettings.overrides).find(([,v])=>
    !/^(?:[0-9]+(?:[.][0-9]{0,8})?|[.][0-9]{1,8})$/.test(v)||Number(v)<=0||Number(v)>1000000)?.[0];
  const fxSignature=JSON.stringify([amounts,reportCurrency,fxSettings]);
  useEffect(()=>{
    fxRevision.current++;setFxPreviews({});setFxError('');setFxLoading(false);setPreview(null);
    return()=>{fxRevision.current++};
  },[fxSignature]);
  async function previewRates(){
    const id=++fxRevision.current;
    setFxLoading(true);setFxError('');setFxPreviews({});setPreview(null);
    try{
      const data=await send('/expenses/preview',{items:amounts,report_currency:reportCurrency,fx_settings:fxSettings});
      if(id===fxRevision.current){
        setFxPreviews(data.quotes);
        setPreview({signature:fxSignature,total:data.total});
      }
    }catch(error){if(id===fxRevision.current)setFxError(t(error.message))}
    finally{if(id===fxRevision.current)setFxLoading(false)}
  }
  const estimate=!review.rows?.length?null:sourceCurrencies.every(c=>c===reportCurrency)
    ?(review.rows[0].total/100).toFixed(2):preview?.signature===fxSignature?preview.total:null;
  const selectedIds=new Set(chosen.map(i=>i.case_id));
  const term=search.trim().toLowerCase();
  const displayedGroups=(onlySelected?allGroups:groups).filter(g=>onlySelected?selectedIds.has(g.case_id):
    !term||[g.title,g.receipt?.filename,...g.bills.map(b=>b.merchant)].join(' ').toLowerCase().includes(term));
  // Limit mounted controls for large reports without changing the saved selection.
  const pageSize=30;
  const lastPage=Math.max(0,Math.ceil(displayedGroups.length/pageSize)-1);
  const currentPage=Math.min(page,lastPage);
  const visibleGroups=displayedGroups.slice(currentPage*pageSize,(currentPage+1)*pageSize);
  function showPage(next){
    setPage(next);
    requestAnimationFrame(()=>document.getElementById('expense-tree')?.scrollIntoView({block:'start'}));
  }
  const [problem,setProblem]=useState(null);
  const [anchor,setAnchor]=useState(null);
  useEffect(()=>{
    if(!problem)return;
    const node=document.getElementById(problem.id);
    if(!node){setSaveError(problem.message);return}
    const section=node.closest('details');
    if(section)section.open=true;
    setAnchor(node.id==='expense-tree'?document.getElementById('expense-tree-feedback'):node.closest('.field')||node);
    node.setAttribute('aria-describedby','expense-issue');
    node.setAttribute('aria-invalid','true');
    node.focus({preventScroll:true});
    node.scrollIntoView?.({block:node.id==='expense-tree'?'start':'center'});
    const clear=()=>setProblem(null);
    node.addEventListener('change',clear);
    node.addEventListener('input',clear);
    return ()=>{
      node.removeAttribute('aria-describedby');
      node.removeAttribute('aria-invalid');
      node.removeEventListener('change',clear);
      node.removeEventListener('input',clear);
    };
  },[problem]);
  function focusExpense(){
    setStep(1);
    const index=allGroups.filter(g=>selectedIds.has(g.case_id)).findIndex(g=>g.case_id===items[review.key]?.case_id);
    setPage(Math.max(0,Math.floor(index/pageSize)));
    setOnlySelected(true);setSearch('');
    const prefix=review.error.startsWith('VAT')?'vat-':review.error.includes('expense date')?'date-':'claim-';
    setProblem({id:prefix+review.key,message:t(review.error)});
  }
  const tripOptions=(Array.isArray(trips.data)?trips.data:[]).filter(p=>p.company_id===Number(company));
  const selectedTrip=tripOptions.find(p=>p.id===Number(trip));
  const legacyTrip=useRef(false);
  useEffect(()=>{
    if(legacyTrip.current||trips.loading||!initial?.trip_profile||initial.trip_profile_id)return;
    const matches=tripOptions.filter(p=>p.name===initial.trip_profile);
    legacyTrip.current=true;
    if(matches.length===1)setTrip(String(matches[0].id));
  },[trips.loading,initial,tripOptions]);
  useEffect(()=>{
    if(trip&&!trips.loading&&!trips.error&&!selectedTrip){
      setTrip('');
      setSaveError(t('Check the selected trip profile.'));
    }
  },[trip,selectedTrip,trips.loading,trips.error]);
  const requiredFields=selectedTrip?.required_fields||['purpose'];
  function update(key,patch){setItems(old=>({...old,[key]:{...old[key],...patch}}))}
  function entry(s){return {kind:s.kind,source_id:s.source_id,case_id:s.case_id,category:'other',claimed_amount:s.available_amount,vat_amount:'0',paid_by:'employee',expense_date:s.date,business_reason:'',invoice_number:'',notes:''}}
  function toggle(s){if(!s.eligible)return;cache.current.set(sourceKey(s),s);const key=s.kind+':'+s.source_id;
    if(items[key])draftPhoto(s.case_id,null);
    const prior=chosen.find(i=>i.case_id===s.case_id);
    const previous=prior&&sources.get(prior.kind+':'+prior.source_id);
    if(!items[key]&&previous&&JSON.stringify(prior)!==JSON.stringify(entry(previous))&&!window.confirm(t('Replace your edits for this receipt?')))return;
    setItems(old=>{const next={...old};if(next[key]){delete next[key];return next}for(const selected of Object.keys(next))if(next[selected].case_id===s.case_id)delete next[selected];next[key]=entry(s);return next})}
  async function loadMore(){if(loading||!hasMore)return;const version=sourceVersion.current;setError('');setLoading(true);try{const data=await request(sourceQuery(offset));if(version!==sourceVersion.current)return;const more=data.rows.filter(g=>!groups.some(old=>old.case_id===g.case_id));
    setGroups(old=>[...old,...more]);if(!term&&more.length)showPage(Math.floor(groups.length/pageSize));setOffset(offset+30);setHasMore(data.has_more)}catch(e){if(version===sourceVersion.current)setError(e.message)}finally{if(version===sourceVersion.current)setLoading(false)}}
  async function selectAll(kind){if(loading)return;
    if(chosen.some(i=>i.kind!==kind)&&!window.confirm(t('Replace existing selections for matching receipts?')))return;const version=sourceVersion.current;setError('');setLoading(true);try{let all=[...groups],nextOffset=offset,more=hasMore;while(more){const data=await request(sourceQuery(nextOffset));if(version!==sourceVersion.current)return;all.push(...data.rows);nextOffset+=30;more=data.has_more}
    all=Array.from(new Map(all.map(group=>[group.case_id,group])).values());for(const g of all)for(const s of [g.receipt,...g.bills])if(s)cache.current.set(sourceKey(s),s);setGroups(all);setOffset(nextOffset);setHasMore(false);setItems(old=>bulkSelection(old,all,kind,entry))}catch(e){if(version===sourceVersion.current)setError(e.message)}finally{if(version===sourceVersion.current)setLoading(false)}}
  async function generate(){
    if(submitting.current||loading||addingCompany)return;
    setAttempted(true);
    if(issue){
      if(issue[0]==='row')return focusExpense();
      setStep(issue[0].startsWith('rate-')?2:issue[0]==='expense-tree'?1:0);
      if(issue[0]==='expense-tree'){setOnlySelected(false);setSearch('');setPage(0)}
      if(issue[0].startsWith('rate-'))setFxOpen(true);
      setProblem({id:issue[0],message:issue[2]||t(missing)});
      return;
    }
    if(exhausted&&(!useCredits||!canSpend))return;
    submitting.current=true;
    setBusy(true);setSaveError('');
    try{
      const payload={company_id:Number(company),trip_profile_id:trip?Number(trip):null,
        title,details,report_currency:reportCurrency,fx_settings:fxSettings,
        items:chosen.map(({case_id,...item})=>({...item,vat_amount:item.vat_amount||'0'}))};
      if(edit){
        await send('/expenses/reports/'+initial.id,{...payload,revision:initial.revision||0},'PUT');
        transferPhotos(user?.id,initial.id,chosen,draftFiles);
        await onSaved();
        return;
      }
      const fingerprint=JSON.stringify(payload);
      if(retryKey.current?.fingerprint!==fingerprint){
        const bytes=crypto.getRandomValues(new Uint8Array(16));
        retryKey.current={fingerprint,id:Array.from(bytes,b=>b.toString(16).padStart(2,'0')).join('')};
      }
      const result=await send('/expenses/reports',{...payload,request_id:retryKey.current.id},'POST',
        {headers:{'X-Pruvs-Use-Credits':exhausted&&useCredits&&canSpend?'true':'false'}});
      transferPhotos(user?.id,result.id,chosen,draftFiles);
      nav('/expenses/'+result.id,{replace:true});
      Promise.resolve().then(()=>refreshMembership?.()).catch(()=>{});
    }catch(e){
      if(e.status===402)Promise.resolve().then(()=>refreshMembership?.()).catch(()=>{});
      if(edit&&e.code==='expense_edit_plan'){
        setSaveError(ro?'Pentru a edita deconturile salvate ai nevoie de Plus sau Pro.':'Editing saved expense reports requires Plus or Pro.');
        return;
      }
      if(edit&&e.status===409){setSaveError(ro?'Decontul a fost modificat. Redeschide-l înainte de editare.':'Report changed. Reopen it before editing.');return}
      setSaveError(e.status?t(e.message):t('Retry after checking your reports for an existing copy.'));
    }finally{submitting.current=false;setBusy(false)}
  }
  function sourceRow(s,label){const key=s.kind+':'+s.source_id;return <div key={key} id={'expense-'+key} className="expense-source"><Check checked={!!items[key]} onChange={()=>toggle(s)} disabled={!s.eligible||busy||loading||(!items[key]&&chosen.length>=1000&&!selectedIds.has(s.case_id))} label={<><strong>{t(label)}</strong> · {money(s.available_amount,s.currency)}<small>{s.date}{s.kind==='bill'&&s.split_status?' · '+t(s.split_status):''}{!s.eligible&&<> · {t(s.reason)}</>}</small></>}/>{items[key]&&<div className="expense-fields">{review.key===key&&<p className="expense-warning" role="alert">{t(review.error)}</p>}<div className="form-grid"><Field label={t('Category')}><select value={items[key].category} onChange={e=>update(key,{category:e.target.value})}>{Object.entries(categories).map(([v,label])=><option key={v} value={v}>{t(label)}</option>)}</select></Field><Field id={ 'date-'+key } label={t('Expense date')} type="date" value={items[key].expense_date} onChange={e=>update(key,{expense_date:e.target.value})}/><Field id={ 'claim-'+key } label={t('Claim amount')+' · '+s.currency} type="number" min="0.01" max={s.available_amount} step="0.01" value={items[key].claimed_amount} onChange={e=>update(key,{claimed_amount:e.target.value})}/><Field id={ 'vat-'+key } label={t('VAT included (enter manually)')} type="number" min="0" max={items[key].claimed_amount} step="0.01" value={items[key].vat_amount} onChange={e=>update(key,{vat_amount:e.target.value})}/><Field label={t('Paid by')}><select value={items[key].paid_by} onChange={e=>update(key,{paid_by:e.target.value})}><option value="employee">{t('Me / employee')}</option><option value="company">{t('Company')}</option></select></Field><Field label={t('Invoice / receipt reference')} maxLength={120} value={items[key].invoice_number} onChange={e=>update(key,{invoice_number:e.target.value})}/></div><Field {...example('business_reason',v=>update(key,{business_reason:v}))} label={t('Business reason for this cost')} maxLength={500} value={items[key].business_reason} onChange={e=>update(key,{business_reason:e.target.value})}/><Field {...example('notes',v=>update(key,{notes:v}))} label={t('Notes / allocation details')} maxLength={500} value={items[key].notes} onChange={e=>update(key,{notes:e.target.value})}/><Link to={s.source_url} target={globalThis.pruvsReceiptSaver?undefined:"_blank"}>{t('Review source')}</Link>
      {(s.can_view_scan??(s.kind==='receipt'))&&(membership?.plan==='free'||s.has_original===false)&&<>
        <p className="muted">{getLanguage()==='ro'?'Fotografia lipsește din cloud. Adaugă o copie pentru PDF. Rămâne doar pe dispozitiv până închizi raportul.':'No cloud photo. Add a copy for the PDF. It stays on this device until you close the report.'}</p>
        <ManualPhoto item={{...s,...items[key]}} index={chosen.indexOf(items[key])} file={draftFiles[s.case_id]}
          disabled={busy} onChange={(_,file)=>draftPhoto(s.case_id,file)}/>
      </>}
      </div>}</div>}
  if(companies.loading||trips.loading)return <Spinner/>;
  if(companies.error||trips.error)return <Panel><Message error={companies.error||trips.error}/><button onClick={()=>{companies.reload();trips.reload()}}>{t('Retry')}</button></Panel>;
  const missingKey=Object.keys(detailLabels).find(k=>(k==='purpose'||requiredFields.includes(k))&&!String(details[k]??'').trim());
  const issue=!selectedCompany?['expense-company','Select a company']:
    trip&&!selectedTrip?['expense-trip','Check the selected trip profile.']:
    missingKey?['trip-'+missingKey,'Complete the required trip fields.',(ro?'Completează câmpul „':'Fill in “')+t(detailLabels[missingKey])+'”.']:
    review.error?.startsWith('Return date')?['trip-return_date',review.error]:
    !title.trim()?['expense-title','Enter a report title.']:
    !chosen.length?['expense-tree','Select at least one expense.']:
    review.key?['row',review.error]:
    review.error?[review.error.includes('advance amount')?'trip-advance_amount':'trip-advance_currency',review.error]:
    invalidDate?['rate-date','Choose a valid exchange rate date no later than today.']:
    invalidRate?['rate-'+invalidRate,'Check the manual exchange rate.']:null;
  const missing=issue?.[1];
  const guidance=issue&&(issue[2]||(issue[0]==='row'?(sources.get(review.key)?.merchant||t('Receipt'))+' · ':'')+t(missing));
  const createCompany=<CompanyProfiles inline onUpdated={async saved=>{
    await companies.reload();setCompany(String(saved.id));setTrip('');
    applyDetails({...initialDetails,cost_center:saved.cost_center||''},true);setAddingCompany(false);
  }}/>;
  if(!companies.data?.length)return <><Title title={t('Prepare your report')}/>{createCompany}</>;
  return <div className="expense-editor" ref={top}>
    {problem&&anchor&&createPortal(<p role="alert" id="expense-issue" className="expense-warning">{problem.message}</p>,anchor)}<Title eyebrow={edit?'#'+initial.id:t("NEW EXPENSE")} title={edit?(ro?'Editează decontul':'Edit report'):t('Prepare your report')}/>
    <nav className="expense-steps" aria-label={ro?'Etapele decontului':'Report steps'}>
      {steps.map((label,n)=><button type="button" disabled={busy||addingCompany} key={n} aria-current={step===n?'step':undefined} onClick={()=>go(n)}>{n+1}. {label}</button>)}
    </nav>
    {issue&&(attempted||step===2||step===1&&issue[0]!=='expense-tree'||step===0&&!!selectedCompany&&issue[0].startsWith('trip-'))&&!fxOpen&&!addingCompany&&createPortal(
      <button type="button" className="expense-float" disabled={loading||busy} onClick={generate}>
        <span aria-live="polite">{guidance}</span><strong>{ro?'Completează':'Go to field'} ↗</strong>
      </button>,document.body)}
    <div hidden={step!==0}><Panel title={t('1. Company and trip')}>
    <p className="muted">{ro?'Exemplele gri sunt opționale. Apasă Tab sau atinge de două ori câmpul gol pentru a le folosi.':'Grey examples are optional. Press Tab or double-tap an empty field to use one.'}</p>
    {<Field id={ 'expense-company' } label={t('Company profile')}><select disabled={edit} value={company} onChange={e=>{if(company&&Object.values(details).some(v=>v&&v!=='0')&&!window.confirm(t('Changing the profile resets the trip details. Continue?')))return;setCompany(e.target.value);setTrip('');const p=companies.data.find(x=>x.id===Number(e.target.value));applyDetails({...initialDetails,cost_center:p?.cost_center||''},true)}}><option value="">{t('Select a company')}</option>{companies.data.map(p=><option key={p.id} value={p.id}>{p.name}{p.tax_id?' · '+p.tax_id:''}</option>)}</select></Field>}
    {selectedCompany&&<CompanyMark company={selectedCompany}/>}
    {selectedCompany&&!selectedCompany.logo_data&&<p className="muted">{t('Add a logo in the company profile before generating the report.')}</p>}
    {!edit&&<button type="button" aria-expanded={addingCompany} onClick={()=>(!addingCompany&&company&&Object.values(details).some(v=>v&&v!=='0')&&!window.confirm(t('Changing the profile resets the trip details. Continue?'))?null:setAddingCompany(v=>!v))}>{t(addingCompany?'Cancel':'Add company')}</button>}{addingCompany&&createCompany}
    <Field id={ 'expense-trip' } label={t('Company trip profile')}><select value={trip} disabled={!company} onChange={e=>{if((trip||Object.entries(details).some(([k,v])=>v&&v!=='0'&&!(k==='cost_center'&&v===selectedCompany?.cost_center)))&&!window.confirm(t('Changing the profile resets the trip details. Continue?')))return;setTrip(e.target.value);const p=tripOptions.find(x=>x.id===Number(e.target.value));const companyRow=companies.data?.find(x=>x.id===Number(company));applyDetails({...initialDetails,cost_center:companyRow?.cost_center||'',...Object.fromEntries(Object.entries(p?.defaults||{}).filter(([key])=>p.enabled_fields.includes(key)))},true)}}><option value="">{t('Enter trip details manually')}</option>{tripOptions.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</select></Field>
    <div className="row wrap"><Link to="/account/companies">{t('Manage company profiles and trip templates')}</Link><button ref={tripButton} type="button" disabled={!company} onClick={()=>setShowTripEditor(true)}>{t('Create or edit trip profile here')}</button></div><div className="form-grid">{Object.entries(detailLabels).filter(([key])=>requiredFields.includes(key)||key==='purpose'||key.endsWith('_date')).map(([key,label])=><Field {...example(key,v=>applyDetails({...details,[key]:v}))} id={'trip-'+key} key={key} label={t(label)} type={key.endsWith('_date')?'date':key==='advance_amount'?'number':'text'} step={key==='advance_amount'?'0.01':undefined} min={key==='advance_amount'?'0':undefined} maxLength={({other_notes:1000,advance_currency:3,origin:180,destination:180,project:150,cost_center:120,approver:150,purpose:500})[key]||300} required={requiredFields.includes(key)} value={details[key]||''} onChange={e=>applyDetails({...details,[key]:key==='advance_currency'?e.target.value.toUpperCase():e.target.value})}/>)}</div><details className="extra-fields"><summary>{t('Optional trip details')}</summary><div className="form-grid">{Object.entries(detailLabels).filter(([key])=>key!=='purpose'&&!key.endsWith('_date')&&!requiredFields.includes(key)&&(!selectedTrip||selectedTrip.enabled_fields.includes(key)||(key==='advance_currency'&&Number(details.advance_amount)>0))).map(([key,label])=><Field {...example(key,v=>applyDetails({...details,[key]:v}))} id={'trip-'+key} key={key} label={t(label)} type={key.endsWith('_date')?'date':key==='advance_amount'?'number':'text'} step={key==='advance_amount'?'0.01':undefined} min={key==='advance_amount'?'0':undefined} maxLength={({other_notes:1000,advance_currency:3,origin:180,destination:180,project:150,cost_center:120,approver:150,purpose:500})[key]||300} required={requiredFields.includes(key)} value={details[key]||''} onChange={e=>applyDetails({...details,[key]:key==='advance_currency'?e.target.value.toUpperCase():e.target.value})}/>)}</div></details><Field {...example('title',setTitle)} id={ 'expense-title' } label={t('Report title')} required maxLength={180} value={title} onChange={e=>setTitle(e.target.value)} /></Panel>{showTripEditor&&<TripProfilesDialog key={company} companies={companies.data||[]} defaultCompanyId={Number(company)} onUpdated={trips.reload} onClose={()=>setShowTripEditor(false)} returnFocusTo={tripButton}/>}
    </div><div hidden={step!==1}>
    {membership?.plan==='free'&&<FreeReceiptNotice/>}
    <Panel title={t('2. Choose receipts and split shares')}><p className="muted">{t('Choose the receipt or your share. A new choice replaces the previous one.')}</p><div className="row wrap"><Field label={t('From date')} type="date" value={periodStart} disabled={loading||busy} onChange={e=>changeDates(e.target.value,periodEnd)}/><Field label={t('To date')} type="date" value={periodEnd} disabled={loading||busy} onChange={e=>changeDates(periodStart,e.target.value)}/><button disabled={loading||busy||(!periodStart&&!periodEnd)} onClick={()=>changeDates('','')}>{t('Clear dates')}</button>{customPeriod&&<button type="button" disabled={loading||busy} onClick={()=>changeDates(...billPeriod(details),true)}>{t('Use trip dates')}</button>}</div><p className="muted">{t(customPeriod?'Custom bill period':'The bill filter follows the trip dates. You can change it without changing the trip.')}</p><p className="muted">{ro?'Perioada filtrează lista. Bonurile selectate rămân în decont, inclusiv cele din afara perioadei.':'Dates filter the list. Selected receipts stay in the report, including those outside the period.'}</p><div className="row wrap"><button disabled={loading||busy||!!term||onlySelected||!!(periodStart&&periodEnd&&periodEnd<periodStart)} onClick={()=>selectAll('receipt')}>{t('Select all owned receipts')}</button><button disabled={loading||busy||!!term||onlySelected||!!(periodStart&&periodEnd&&periodEnd<periodStart)} onClick={()=>selectAll('bill')}>{t('Select all my settled split shares')}</button><button type="button" disabled={busy||loading||!chosen.length} onClick={()=>{if(window.confirm(t('Clear all selected expenses?'))){setItems({});setDraftFiles({});setOnlySelected(false)}}}>{t('Clear selection')}</button><button type="button" aria-pressed={onlySelected} disabled={loading||busy} onClick={()=>{setPage(0);setSearch('');setOnlySelected(x=>!x)}}>{t(onlySelected?'Show all sources':'Show selected only')} · {chosen.length}</button></div><p className="muted">{t('Review the dates. Receipt dates default to the scan date and split shares use the settlement or creation date.')}</p>
      {!onlySelected&&<Field type="search" label={t('Search loaded receipts')} value={search} onChange={e=>{setPage(0);setSearch(e.target.value)}}/>}
      <div tabIndex={-1} id="expense-tree" className="expense-tree"><div id="expense-tree-feedback"/>
      {error&&<Message error={error}/>}
      {error&&!groups.length&&!(periodStart&&periodEnd&&periodEnd<periodStart)&&<button onClick={()=>setRetry(v=>v+1)}>{t('Retry')}</button>}
      {chosen.length>=1000&&<p role="status">{t('Limit reached. Create a separate report for additional expenses.')}</p>}{visibleGroups.map(group=><div className="expense-branch" key={group.case_id}><h3>{group.title}</h3>{group.receipt?sourceRow(group.receipt,'Entire receipt'):<small>{t('Shared receipt')}</small>}{group.bills.length>0&&<div className="expense-children"><strong>{t('Split bills')}</strong>{group.bills.map(b=>sourceRow(b,'My split share'))}</div>}</div>)}</div>{loading&&<Spinner/>} {lastPage>0&&<div className="row wrap">
        <button disabled={busy||loading||!currentPage} onClick={()=>showPage(currentPage-1)}>{t('Previous expenses')}</button>
        <span aria-live="polite">{currentPage+1} / {lastPage+1}</span>
        <button disabled={busy||loading||currentPage===lastPage} onClick={()=>showPage(currentPage+1)}>{t('Next expenses')}</button>
      </div>}
      {hasMore&&!onlySelected&&currentPage===lastPage&&<button disabled={loading||busy} onClick={loadMore}>{t('Load more receipts')}</button>}{!displayedGroups.length&&!loading&&!error&&<Empty>{t(onlySelected?'No expenses selected.':term?'No matches in loaded receipts.':'No eligible bills or receipts yet.')}</Empty>}</Panel>
    </div><div hidden={step!==2}><Panel title={t('3. Review and generate')}>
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
      </div>
      {!edit&&usage&&<div className="usage-at-capture">
        <strong>{t("Expense reports:")} {usage.used}/{usage.allowance} {t("this month")}</strong>
        {exhausted&&(canSpend?<label><input type="checkbox" checked={useCredits} onChange={e=>setUseCredits(e.target.checked)}/>
          {t('Spend credits for this report')} · {price} PC ({membership.credits} {t('PC available)')}</label>:
          <Link to="/subscription">{t('Monthly allowance used. View plans and credits.')}</Link>)}
      </div>}
      <button disabled={busy} onClick={()=>{setFxOpen(true);setFxError('')}}>{t('Currency setup')}</button>{estimate!==null&&<p role="status"><strong>{t('Estimated converted total')}: {estimate+' '+reportCurrency}</strong><small> · {t('Preview only; final rates are recorded when generating the report.')}</small></p>}<p className="muted">{fxProvider.toUpperCase()} · {reportCurrency} · {rateMode==='expense'?t('Each expense date'):rateDate||t('Select a rate date')} · {sourceCurrencies.filter(k=>k!==reportCurrency&&overrides[k]).length} {t('manual rates')}</p><p className="muted">{t('Original claim amounts remain unchanged. The report saves each reference rate and its date or manual status.')}</p>{saveError&&<><Message error={saveError}/><Link to="/expenses" target={globalThis.pruvsReceiptSaver?undefined:"_blank"}>{t('Previous reports')}</Link></>}<button className="primary" disabled={busy||loading||addingCompany||!!(!issue&&exhausted&&(!useCredits||!canSpend))} onClick={generate}>{busy?t('Generating…'):edit?(ro?'Salvează modificările':'Save changes'):t('Generate expense report')}</button></Panel>{fxOpen&&<div className="currency-dialog-backdrop" onClick={()=>setFxOpen(false)} onKeyDown={e=>{if(e.key==='Escape')setFxOpen(false)}}><section className="currency-dialog" role="dialog" aria-modal="true" aria-label={t('Currency setup')} onClick={e=>e.stopPropagation()}><h2>{t('Currency setup')}</h2>
      <Field label={t('Exchange rate date')}><select value={rateMode} onChange={e=>setRateMode(e.target.value)}>
        <option value="expense">{t('Each expense date')}</option>
        <option value="fixed">{t('One date for all expenses')}</option>
      </select></Field>
      {rateMode==='fixed'?<Field id="rate-date" type="date" label={t('Select a rate date')} required max={today} value={rateDate} onChange={e=>setRateDate(e.target.value)}/>:<p>{t('Rates follow the editable Expense date on each selected receipt or split share.')}</p>}
      <p className="muted">{t('If no rate was published that day, the last published rate from the previous seven days is used.')}</p>
      {invalidDate&&<Message error={t('Choose a valid exchange rate date no later than today.')}/>}
      <div className="form-grid"><Field label={t('Reference source')}><select value={fxProvider} onChange={e=>{setFxProvider(e.target.value);setFxPreviews({})}}><option value="bnr">{t("BNR")}</option><option value="ecb">{t("ECB")}</option></select></Field><Field label={t('Reference total currency')}><select value={reportCurrency} onChange={e=>{setReportCurrency(e.target.value);setOverrides({});setFxPreviews({})}}>{[...new Set(['RON',...Object.keys(config?.currencies||{}),...sourceCurrencies])].map(code=><option key={code} value={code}>{code}</option>)}</select></Field></div>{sourceCurrencies.filter(c=>c!==reportCurrency).map(currency=><div className="expense-rate" key={currency}><Field id={'rate-'+currency} label={`1 ${currency} = ${reportCurrency} · ${t('Manual rate (optional)')}`} type="number" min="0.00000001" step="any" value={overrides[currency]||''} onChange={e=>{setOverrides({...overrides,[currency]:e.target.value});setFxPreviews({})}}/>
        <div aria-live="polite" style={{maxHeight:180,overflowY:'auto'}}>
          {Object.values(fxPreviews).filter(q=>q.currency===currency).sort((a,b)=>(a.requested_date||'').localeCompare(b.requested_date||'')).map(q=>
            <div key={q.requested_date||'manual'}><small>{q.manual?t('Manual rate'):q.requested_date} · 1 {currency} = {q.rate} {reportCurrency}
            {!q.manual&&<> · {q.provider.toUpperCase()} · {t('Published')} {q.date}</>}</small></div>)}
        </div>
      </div>)}<p className="muted">{t('Manual rates apply to all dates for that currency.')} {t('A manual rate is identified as manual in the report and is never presented as a published BNR or ECB rate.')}</p>{(invalidRate||review.error||fxError)&&<Message error={invalidRate?t('Check the manual exchange rate.'):t(review.error||fxError)}/>}<div className="row wrap">{estimate!==null&&<p><strong>{t('Estimated converted total')}: {estimate+' '+reportCurrency}</strong></p>}<button disabled={invalidDate||fxLoading||!sourceCurrencies.length||!!review.error||invalidRate} onClick={previewRates}>{t(fxLoading?'Loading rates…':'Preview rates')}</button><button className="primary" disabled={invalidDate} onClick={()=>setFxOpen(false)}>{t('Done')}</button></div></section></div>}</div>
    <div className="expense-navigation">
      {edit&&<button disabled={busy} onClick={onCancel}>{t('Cancel')}</button>}
      {step>0&&<button disabled={busy} onClick={()=>go(step-1)}>{ro?'Înapoi':'Back'}</button>}
      {step<2&&<button className="primary" disabled={busy||addingCompany} onClick={()=>{setAttempted(true);go(step+1)}}>{ro?'Continuă':'Next'} →</button>}
    </div>
  </div>
}
export function ExpenseView(){
  const [editing,setEditing]=useState(false);
  const {id}=useParams();const report=useLoad(()=>request('/expenses/reports/'+id),[id]);const r=report.data;
  const {user,membership}=useApp()||{};
  const free=membership?.plan==='free',ro=getLanguage()==='ro';
  const scope=String(user?.id)+'/'+id;
  const {search}=useLocation();
  const [focus,setFocus]=useState(null);
  const [photos,setPhotos]=useState({scope,files:{}});
  const files=photos.scope===scope?photos.files:{};
  useEffect(()=>{
    if(!r||String(r.id)!==String(id))return;
    if(pendingPhotos?.scope===scope){
      const selected=pendingPhotos.files;
      pendingPhotos=null;
      const attached={};
      r.items.forEach((item,index)=>{
        if(item.can_view_scan&&selected.has(item.case_id))attached[index]=selected.get(item.case_id);
      });
      setPhotos({scope,files:attached});
    }
    const query=new URLSearchParams(search);
    const ordinal=Number(query.get('receipt'));
    const target=query.has('case')?Number(query.get('case')):r.original_order?.[ordinal-1];
    const number=target?r.items.findIndex(i=>i.case_id===target)+1:ordinal;
    if(Number.isInteger(number)&&r.items[number-1]?.can_view_scan)setFocus({number});
    else if(Number.isInteger(number)&&r.items[number-1]){
      const claim=document.getElementById('report-claim-'+number);
      if(claim)claim.open=true;
      const row=document.getElementById('report-row-'+number);
      (row?.getClientRects().length?row:claim)?.scrollIntoView?.({block:'center'});
    }
  },[scope,r,search,id]);
  function changePhoto(index,file){
    const next={...files};
    if(file)next[index]=file;else delete next[index];
    setPhotos({scope,files:next});setPdfReady(false);setPdfError('');
  }
  const eligible=(r?.items||[]).filter(i=>i.case_id&&(i.can_view_scan??(i.kind==='receipt'))).length;
  const [pdfReady,setPdfReady]=useState(false);
  const queue=React.useContext(PdfContext);
  const [savingPdf,setPdfBusy]=useState(false),[pdfError,setPdfError]=useState('');
  const pdfBusy=savingPdf||!!queue?.busy;
  function downloadPdf(scans=true){
    if(pdfBusy)return;
    if(!queue)return deviceDownload(scans);
    if(scans&&(free||Object.keys(files).length))return queue.run(()=>deviceDownload(scans));
    return queue.start(r,scans);
  }
  async function deviceDownload(scans){setPdfReady(false);setPdfBusy(true);setPdfError('');try{
    const params=new URLSearchParams({lang:getLanguage(),scans:String(scans&&!free)});
    if(free&&scans){
      const count=Object.keys(files).length;
      if(eligible&&!count){
        document.getElementById('expense-pictures')?.scrollIntoView?.({block:'start'});
        setPdfError(ro?'Adaugă manual fotografiile bonurilor sau descarcă rezumatul.':'Add your receipt photos manually or download the summary.');return;
      }
      if(count<eligible&&!window.confirm(ro?'Lipsesc fotografii. Continui doar cu cele selectate?':'Some photos are missing. Continue with the selected photos only?'))return;
      if(count)params.set('local','true');
    }
    if(scans&&!free&&Object.keys(files).length)params.set('manual_rows',Object.keys(files).join(','));
    const response=await fetch('/api/v1/expenses/reports/'+id+'/pdf?'+params,{credentials:'same-origin',cache:'no-store',headers:headers()});
    if(!response.ok){const error=await response.json().catch(()=>({}));throw new Error(error.detail||t('Could not generate expense PDF.'))}
    let blob=await response.blob();
    if(!blob.size||!blob.type.startsWith('application/pdf'))throw new Error(t('Could not generate expense PDF.'));
    if(scans&&Object.keys(files).length){
      try{
        const {appendPictures}=await import('./expenseLocalPdf');
        blob=await appendPictures(blob,files,r,ro);
      }catch{
        setPdfError(ro?'Nu s-au putut atașa imaginile. Verifică fotografiile sau alege imagini mai mici.':'Could not attach the photos. Check the images or choose smaller files.');return;
      }
    }
    setPdfReady(await saveExpense(blob,'pruvs-expense-'+id+(scans?'.pdf':'-summary.pdf')));
  }catch(error){setPdfError(error.message||t('Could not save the report.'))}finally{setPdfBusy(false)}}
  const [csvBusy,setCsvBusy]=useState(false);
  async function download(){
    setCsvBusy(true);setPdfReady(false);setPdfError('');
    try{
      const blob=new Blob([expenseCsv(r,categories,t)],{type:'text/csv;charset=utf-8'});
      await saveExpense(blob,'pruvs-expense-'+r.id+'.csv');
    }catch{setPdfError(t('Could not save the report.'))}finally{setCsvBusy(false)}
  }
  async function printReport(){
    try{
      if(globalThis.pruvsReceiptSaver)await globalThis.pruvsReceiptSaver.printReport();
      else window.print();
    }catch{setPdfError(t('Could not save the report.'))}
  }
  if(report.loading)return <Spinner/>;if(report.error)return <Message error={report.error}/>;if(!r)return null;
  const canEdit=['plus','business','pro'].includes(membership?.plan);
  if(editing&&canEdit)return <ExpenseNew key={r.id} initial={r}
    localFiles={Object.fromEntries(Object.entries(files).map(([n,file])=>[r.items[n].case_id,file]))}
    onCancel={()=>setEditing(false)} onSaved={async()=>{
      setPhotos({scope,files:{}});setFocus(null);setPdfReady(false);setPdfError('');
      await report.reload();setEditing(false);
    }}/>;
  function supplier(item,index){
    const name=item.merchant||t('Receipt')+' #'+(index+1);
    return (item.can_view_scan??(item.kind==='receipt'))?
      <button type="button" className="supplier-link" onClick={()=>setFocus({number:index+1})}>{name}</button>:
      <Link to={item.source_url}>{name}</Link>;
  }
  const vatTotals=new Map();
  for(const item of r.items)vatTotals.set(item.currency,(vatTotals.get(item.currency)||0)+Math.round(Number(item.vat_amount||0)*100));
  const travel=Object.entries(detailLabels).filter(([key])=>!['purpose','origin','destination','departure_date','return_date','project','cost_center','approver','advance_amount','advance_currency'].includes(key)&&r.details[key]);
  return <div className="expense-print">{queue?.busy&&<p role="status">{ro?'Pregătim PDF-ul. Vei primi o notificare când este gata.':'Preparing your PDF. We’ll notify you when it’s ready.'}</p>}{!r.company.logo_data&&<p className="muted no-print">{t('No logo was saved with this report.')}</p>}{r.company.logo_data&&<img className="report-logo" alt={t("Company logo")} src={r.company.logo_data}/>}<Title eyebrow={t("EXPENSE REPORT" )} title={r.title} action={<div className="row wrap no-print">{canEdit?<button disabled={csvBusy||pdfBusy} onClick={()=>setEditing(true)}>{ro?'Editează decontul':'Edit report'}</button>:free?<Link className="secondary" to="/subscription">{ro?'Editează deconturile cu Plus sau Pro':'Edit reports with Plus or Pro'}</Link>:null}<button disabled={csvBusy||pdfBusy} onClick={()=>downloadPdf(true)}>{t(pdfBusy?'Preparing PDF…':'Download PDF with scans')}</button><button disabled={csvBusy||pdfBusy} onClick={()=>downloadPdf(false)}>{t('Download summary PDF')}</button><button disabled={csvBusy||pdfBusy} onClick={printReport}>{t('Print summary')}</button><button disabled={csvBusy||pdfBusy} onClick={download}>{t('Export CSV')}</button></div>}>#{r.id} · {new Date(r.created_at+'Z').toLocaleDateString(document.documentElement.lang||undefined)}{r.trip_profile?' · '+r.trip_profile:''}</Title>{free&&eligible>0&&<div className="no-print"><FreeReceiptNotice/><a href="#expense-pictures" onClick={e=>{e.preventDefault();document.getElementById('expense-pictures')?.scrollIntoView?.({block:'start'})}}>{ro?'Imagini ale bonurilor':'Receipt images'} · {Object.keys(files).length} / {eligible}</a></div>}{savingPdf&&<div className="pdf-assembly no-print" role="status"><Mark kind="report"/>{t('Preparing PDF…')}</div>}{pdfReady&&<div className="no-print"><Message>{t('PDF ready')}</Message></div>}{pdfError&&<Message error={pdfError}/>}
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
      <div className="claim-list no-print">{r.items.map((i,n)=><details key={n} id={'report-claim-'+(n+1)}>
        <summary>{supplier(i,n)} · {money(i.claimed_amount,i.currency)}</summary>
        <p>{i.expense_date} · {t(categories[i.category]||i.category)} · {t(i.kind==='bill'?'Personal split share':'Receipt')}</p>
        <p>{i.invoice_number||i.filename} · {[i.business_reason,i.notes].filter(Boolean).join(' · ')}</p>
        <p>{t('VAT entered')} · {money(i.vat_amount,i.currency)} · {t(i.paid_by==='employee'?'Employee':'Company')}</p>
        <Link to={i.source_url}>{t('View source')}</Link>
      </details>)}</div><div className="table-scroll"><table><thead><tr>{['Date','Source type','Category','Supplier / source','Receipt / invoice','Business reason','Claim','VAT entered','Paid by'].map(h=><th key={h}>{t(h)}</th>)}</tr></thead><tbody>{r.items.map((i,n)=><tr id={'report-row-'+(n+1)} key={n}><td>{i.expense_date}</td><td>{t(i.kind==='bill'?'Personal split share':'Receipt')}</td><td>{t(categories[i.category]||i.category)}</td><td>{supplier(i,n)}<small className="no-print"><Link to={i.source_url}>{t('View source')}</Link></small></td><td>{i.invoice_number||i.filename||'—'}</td><td>{[i.business_reason,i.notes].filter(Boolean).join(' · ')||'—'}</td><td>{money(i.claimed_amount,i.currency)}</td><td>{money(i.vat_amount,i.currency)}</td><td>{t(i.paid_by==='employee'?'Employee':'Company')}</td></tr>)}</tbody></table></div></Panel>
    {r.reference_conversion&&Object.keys(r.totals).some(c=>c!==r.reference_conversion.currency)&&<Panel title={t('Reference currency conversion')}><strong>{money(r.reference_conversion.total,r.reference_conversion.currency)}</strong><p className="muted">{r.reference_conversion.date_mode==='fixed'?t('Exchange rate date')+' · '+r.reference_conversion.rate_date:
        r.reference_conversion.date_mode==='expense'?t('Each expense date'):t('Indicative reference at report creation; the original claim amounts remain authoritative.')}
        {' '}{r.reference_conversion.manual&&t('Includes manual rates.')}</p>
        {(r.reference_conversion.source_urls||[r.reference_conversion.source_url]).filter(Boolean).map(url=>
          <a key={url} href={url} target={globalThis.pruvsReceiptSaver?undefined:"_blank"} rel="noreferrer">{t('Reference source')} · {r.reference_conversion.provider?.toUpperCase()} {url.match(/rates(\d{4})/)?.[1]} </a>)}
        <div>{r.items.filter(i=>i.fx_rate&&i.currency!==r.reference_conversion.currency).map((i,n)=><small key={n}>{i.expense_date} · {money(i.claimed_amount,i.currency)} → {money(i.converted_amount,r.reference_conversion.currency)} · 1 {i.currency} = {i.fx_rate} {r.reference_conversion.currency} ({i.fx_manual?t('Manual rate'):((i.fx_provider||'ecb').toUpperCase()+' '+(i.fx_date||''))})<br/></small>)}</div></Panel>}
    <Panel title={t('Totals by currency')}><div className="table-scroll"><table><thead><tr>{['Currency','Expense total','VAT included','Company paid','Employee paid','Company advance','Balance'].map(h=><th key={h}>{t(h)}</th>)}</tr></thead><tbody>{Object.entries(r.totals).map(([currency,total])=><tr key={currency}><td>{currency}</td><td>{money(total,currency)}</td><td>{money((vatTotals.get(currency)||0)/100,currency)}</td><td>{money(Number(total)-Number(r.employee_paid?.[currency]||0),currency)}</td><td>{money(r.employee_paid?.[currency]||0,currency)}</td><td>{r.details.advance_currency===currency?money(r.details.advance_amount,currency):'—'}</td><td>{t(Number(r.reimbursement?.[currency])<0?'Return to company':'Reimbursement balance')} · {money(Math.abs(Number(r.reimbursement?.[currency]||0)),currency)}</td></tr>)}</tbody></table></div><p className="muted">{t('Prepared from saved Pruvs data and your entries. Check original receipts, company policy, VAT treatment, and required signatures before submission.')}</p><div className="signatures"><span>{t('Prepared by')} ____________________</span><span>{t('Approved by')} ____________________</span><span>{t('Date')} ____________________</span></div></Panel>
    <ExpensePictures key={scope} report={r} free={free} files={files} focus={focus} disabled={pdfBusy} onChange={changePhoto}/>
    <a className="report-brand" href="https://pruvs.io/" target={globalThis.pruvsReceiptSaver?undefined:"_blank"} rel="noopener noreferrer" aria-label={t('Open Pruvs Core')}>
      <span>Powered by Pruvs<img src="/static/pruvs-logo.png" alt="Pruvs"/></span>
      <QRCodeSVG value="https://pruvs.io/" level="M" marginSize={4} size={104} title={t('Open Pruvs Core')}/>
    </a>
  </div>
}
