import {t} from './i18n';
import React,{useState,useRef} from 'react';
import {Building2, ImagePlus, Trash2} from 'lucide-react';
import {request,send} from './api';
import {useLoad,Panel,Field,Message} from './common';
import './expenses.css';

const blank={name:'',tax_id:'',registration_number:'',vat_number:'',address:'',country:'',department:'',cost_center:'',logo_data:null};
const labels={name:'Company legal name',tax_id:'Tax / company ID',registration_number:'Registration number',vat_number:'VAT number',address:'Registered address',country:'Country',department:'Department',cost_center:'Default cost center'};
const limits={name:180,tax_id:80,registration_number:80,vat_number:80,address:500,country:100,department:120,cost_center:120};
const invalid='Choose a valid, non-animated PNG, JPEG or WebP logo up to 2 MB and 12 megapixels.';

export function CompanyMark({company}){
  if(!company)return null;
  return <div className="company-mark">
    {company.logo_data?<img src={company.logo_data} alt={t('Company logo')}/>:<Building2 size={26} aria-hidden="true"/>}
    <div><strong>{company.name}</strong><small>{[company.tax_id,company.department,company.country].filter(Boolean).join(' · ')}</small></div>
  </div>;
}

export default function CompanyProfiles({onUpdated,inline=false}){
  const profiles=useLoad(()=>inline?Promise.resolve([]):request('/expenses/companies'),[inline]);
  const [form,setForm]=useState(blank),[id,setId]=useState(null),[error,setError]=useState(''),[notice,setNotice]=useState(''),[busy,setBusy]=useState(false);
  const input=useRef(null),editor=useRef(null);
  async function run(fn){
    setBusy(true);setError('');setNotice('');
    try{
      const saved=await fn();
      await profiles.reload();
      await onUpdated?.(saved);
      setNotice(t('Company profiles updated.'));
    }catch(e){setError(t(e.message))}finally{setBusy(false)}
  }
  async function pick(file){
    if(!file)return;
    setError('');setNotice('');setBusy(true);
    try{
      if(!['image/png','image/jpeg','image/webp'].includes(file.type)||file.size>2*1024*1024)throw Error();
      const url=await new Promise((ok,fail)=>{
        const reader=new FileReader();
        reader.onload=()=>ok(reader.result);reader.onerror=fail;reader.readAsDataURL(file);
      });
      const image=new Image();image.src=url;await image.decode();
      if(image.naturalWidth*image.naturalHeight>12000000)throw Error();
      setForm(old=>({...old,logo_data:url}));
    }catch{setError(t(invalid))}finally{setBusy(false)}
  }
  function edit(profile){
    setId(profile?.id||null);setForm(profile||blank);setNotice('');setError('');
    if(profile)editor.current?.scrollIntoView?.({block:'center'});
  }
  return <Panel className="expense-companies" title={inline?null:t('Company profiles for expenses')}>
    {profiles.error&&<Message error={profiles.error}/>}
    {notice&&<Message>{notice}</Message>}
    {profiles.data?.map(p=><div className="company-line" key={p.id}>
      <CompanyMark company={p}/>
      <div className="row wrap">
        <button disabled={busy} onClick={()=>edit(p)}>{t('Edit')}</button>
        <button disabled={busy} onClick={()=>{
          if(confirm(t('Delete this company and its trip profiles? Saved reports will stay available.')))
            run(async()=>{await request('/expenses/companies/'+p.id,{method:'DELETE'});if(id===p.id)edit(null)});
        }}>{t('Remove')}</button>
      </div>
    </div>)}
    <h3 ref={editor}>{id?t('Edit company'):t('New company profile')}</h3>
    <form onSubmit={e=>{
      e.preventDefault();if(busy)return;
      if(!form.name.trim()){setError(t('Enter the company name.'));return}
      run(async()=>{
        const saved=await send('/expenses/companies'+(id?'/'+id:''),form,id?'PUT':'POST');
        edit(null);return saved;
      });
    }}>
      <div className="logo-editor">
        <div className="logo-sample">{form.logo_data?<img src={form.logo_data} alt={t('Company logo')}/>:<ImagePlus aria-hidden="true"/>}</div>
        <div>
          <strong>{t('Company logo')}</strong>
          <small>{t('Optional · PNG, JPEG or WebP · 2 MB max')}</small>
          <div className="row wrap">
            <input ref={input} hidden type="file" accept="image/png,image/jpeg,image/webp" aria-label={t('Company logo')} onChange={e=>{pick(e.target.files?.[0]);e.target.value=''}}/>
            <button type="button" disabled={busy} onClick={()=>input.current?.click()}>{t(form.logo_data?'Replace logo':'Upload logo')}</button>
            {form.logo_data&&<button type="button" disabled={busy} onClick={()=>{setForm({...form,logo_data:null});setError('')}}><Trash2 size={15}/>{t('Remove logo')}</button>}
          </div>
        </div>
      </div>
      <p className="muted">{t('Changes apply to new reports only.')}</p>
      {error&&<Message error={error}/>}
      <div className="form-grid">{Object.entries(labels).map(([key,label])=><Field key={key} label={t(label)} maxLength={limits[key]} disabled={busy} required={key==='name'} value={form[key]||''} onChange={e=>setForm({...form,[key]:e.target.value})}/>)}</div>
      <div className="row wrap"><button className="primary" disabled={busy}>{t(id?'Save company':'Add company')}</button>{id&&<button type="button" disabled={busy} onClick={()=>edit(null)}>{t('Cancel')}</button>}</div>
    </form>
  </Panel>
}
