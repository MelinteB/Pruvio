import React, {useEffect, useRef, useState} from 'react';
import {getLanguage} from './i18n';
import {money} from './api';

function draftRow(row={}) {
  const quantity=String(row.quantity || 1);
  const unit_price=row.unit_price == null ?
    (row.total_price ? (row.total_price/Number(quantity)).toFixed(2) : '') :
    Number(row.unit_price).toFixed(2);
  return {name:String(row.name || ''),quantity,unit_price,detected:row.total_price};
}

function amount(row) {
  const qty=row.quantity.replace(',','.'), price=row.unit_price.replace(',','.');
  if(!/^\d{1,5}(\.\d{1,3})?$/.test(qty)||!/^\d{1,7}(\.\d{1,2})?$/.test(price))return 0;
  return Math.round(Math.round(Number(qty)*1000)*Math.round(Number(price)*100)/1000);
}

export default function ReceiptReview({draft,busy,submit,cancel,preview,pdf,error}) {
  const label=(en,ro)=>getLanguage()==='ro'?ro:en;
  const [rows,setRows]=useState(()=>draft.items.length?draft.items.map(draftRow):[draftRow()]);
  const heading=useRef(null), list=useRef(null);
  const [showPhoto,setPhoto]=useState(false);
  useEffect(()=>{heading.current?.focus({preventScroll:true});heading.current?.scrollIntoView({block:'center'})},[]);
  const diff=Math.round(draft.total*100)-rows.reduce((sum,row)=>sum+amount(row),0);
  const valid=rows.length>0&&diff===0&&rows.every(row=>row.name.trim()&&amount(row)>0);
  const fmt=c=>money(c/100,draft.currency);
  const change=(i,key,value)=>setRows(old=>old.map((r,j)=>i===j?{...r,[key]:value}:r));
  const suspect=rows.findIndex(r=>!r.name.trim()||!amount(r)||
    (r.detected!=null&&amount(r)!==Math.round(r.detected*100)));
  const repeated=diff?rows.findIndex(r=>amount(r)===Math.abs(diff)):-1;
  const target=suspect>=0?suspect:repeated;
  const jump=i=>{
    const row=list.current?.children[i];
    if(row)row.scrollIntoView({block:'center'});
  };
  function add(){
    const next=rows.length;
    setRows([...rows,draftRow()]);
    requestAnimationFrame(()=>{jump(next);list.current?.children[next]?.querySelector('input')?.focus()});
  }
  useEffect(()=>{if(error)heading.current?.scrollIntoView({block:'center'})},[error]);
  return <section style={{marginBlock:8,minWidth:0}}>
    <h2 ref={heading} tabIndex={-1}>{label('Check your receipt','Verifică bonul')}</h2>
    {error&&<p role="alert">{error}</p>}
    <div role="status" style={{padding:14,background:'rgba(80,140,233,.12)',borderRadius:16}}>
      <strong style={{fontSize:'1.18rem'}}>{diff>0?label('Missing ','Lipsesc '):diff<0?label('Over by ','În plus '):label('Difference ','Diferență ')}{fmt(Math.abs(diff))}</strong>
      <div>{label('Receipt','Bon')} {money(draft.total,draft.currency)} · {label('Items','Produse')} {fmt(Math.round(draft.total*100)-diff)}</div>
      <p>{valid?label('Totals match. Check the items before saving.','Totalurile coincid. Verifică produsele înainte de salvare.'):
        suspect>=0?label('Check the name, quantity and unit price on line ','Verifică denumirea, cantitatea și prețul unitar la rândul ')+(suspect+1)+'.':
        diff>0?label('Look for skipped rows, repeated purchases and bottle deposits. Check multipacks against the printed quantity.','Caută rânduri omise, produse repetate și garanții SGR. Verifică numărul de bucăți.'):
        label('Check for extra rows, incorrect quantities or a missed discount. Keep genuine repeats.','Verifică rândurile în plus, cantitățile și reducerile omise. Păstrează produsele repetate pe bon.')}</p>
      {target>=0&&<button type="button" onClick={()=>jump(target)}>{suspect>=0?label('Check line ','Verifică rândul '):label('Same amount on line ','Aceeași sumă la rândul ')}{target+1} · {rows[target].name.slice(0,22)}</button>}
    </div>
    <div className="row wrap" style={{marginBlock:10}}>
      <button onClick={()=>setPhoto(!showPhoto)} aria-expanded={showPhoto}>{showPhoto?label('Hide original','Ascunde bonul'):label('View original','Vezi bonul')}</button>
      <button disabled={busy||rows.length>=300} onClick={add}>+ {label('Add item','Adaugă produs')}</button>
    </div>
    {showPhoto&&<div style={{maxHeight:'38dvh',overflow:'auto'}}>{pdf?<iframe title={label('Original','Bon')} src={preview} style={{width:'100%'}}/>:<img alt={label('Receipt photo','Fotografia bonului')} src={preview} style={{display:'block',width:'100%'}}/>}</div>}
    <div ref={list} style={{maxHeight:'42dvh',overflowY:'auto',paddingRight:4}}>
    {rows.map((row,i)=><div key={i} style={{padding:10,borderBottom:'1px solid #8797ae55',background:i===target?'rgba(234,160,40,.15)':undefined}}>
      <label>{label('Item','Produs')} {i+1}
        <input style={{width:'100%'}} disabled={busy} maxLength={255} value={row.name} onChange={e=>change(i,'name',e.target.value)}/>
      </label>
      <div style={{display:'grid',gridTemplateColumns:'minmax(0,2fr) minmax(0,3fr)',gap:8,marginBlock:8}}>
        {['quantity','unit_price'].map((key,j)=><label key={key} style={{minWidth:0}}>
          {j?label('Unit price','Preț unitar'):label('Qty','Cantitate')}
          <input style={{width:'100%',minWidth:0}} disabled={busy} inputMode="decimal" value={row[key]} onChange={e=>change(i,key,e.target.value)}/>
        </label>)}
      </div>
      <div className="row wrap" style={{justifyContent:'space-between'}}>
        <strong>{amount(row)?fmt(amount(row)):'—'}</strong>
        {row.detected!=null&&amount(row)!==Math.round(row.detected*100)&&<small>{label('Scanned','Scanat')} {money(row.detected,draft.currency)}</small>}
        <button disabled={busy} onClick={()=>setRows(rows.filter((_,j)=>i!==j))}>{label('Remove','Elimină')}</button>
      </div>
    </div>)}
    </div>
    <p className="muted">{label('Nothing saved yet. Review within 30 minutes.','Bonul nu a fost salvat. Verifică în 30 de minute.')}</p>
    <button className="primary full" disabled={!valid||busy} onClick={()=>submit({token:draft.token,items:rows.map(({name,quantity,unit_price})=>({name,quantity,unit_price}))})}>{busy?label('Saving…','Se salvează…'):label('Save reviewed receipt','Salvează bonul verificat')}</button>
    <button disabled={busy} onClick={cancel}>{label('Discard changes','Renunță la modificări')}</button>
  </section>
}
