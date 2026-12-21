import ReceiptPhoto from './ReceiptPhoto';
import React, {useEffect, useRef, useState} from 'react';
import {getLanguage} from './i18n';
import {money} from './api';

import {amount, grossAmount, cleanName, decimal, draftRow, reviewItem} from './receipt-entry';

export default function ReceiptReview({draft,busy,submit,cancel,preview,pdf,error}) {
  const label=(en,ro)=>getLanguage()==='ro'?ro:en;
  const [rows,setRows]=useState(()=>draft.items.length?draft.items.map(draftRow):[draftRow()]);
  const heading=useRef(null), list=useRef(null);
  const [showPhoto,setPhoto]=useState(false);
  useEffect(()=>{heading.current?.focus({preventScroll:true});heading.current?.scrollIntoView?.({block:'center'})},[]);
  const diff=Math.round(draft.total*100)-rows.reduce((sum,row)=>sum+amount(row),0);
  const valid=rows.length>0&&diff===0&&rows.every(row=>row.name.trim()&&amount(row)!==0);
  const savings=rows.reduce((sum,r)=>sum+(r.kind==='discount'?-amount(r):r.discount!=null&&amount(r)?grossAmount(r)-amount(r):0),0);
  const fmt=c=>money(c/100,draft.currency);
  const change=(i,key,value)=>setRows(old=>old.map((r,j)=>i===j?{...r,[key]:value,edited:r.edited||(key!=='name'&&decimal(value)!==decimal(r[key]))}:r));
  const incomplete=rows.findIndex(r=>!r.name.trim()||!amount(r));
  const suspect=incomplete>=0?incomplete:rows.findIndex(r=>
    !r.edited&&r.detected!=null&&amount(r)!==Math.round(r.detected*100));
  const repeated=diff&&incomplete<0?rows.findIndex(r=>amount(r)===Math.abs(diff)):-1;
  const target=suspect>=0?suspect:repeated;
  const [editing,setEditing]=useState(target>=0?target:null);
  const jump=i=>{
    setEditing(i);
    requestAnimationFrame(()=>{
      const view=list.current,row=view?.children[i];
      if(row)view.scrollTop=row.getBoundingClientRect().top-view.getBoundingClientRect().top+view.scrollTop;
    });
  };
  function add(price="",next=rows.length,discount=false){
    const item=draftRow({unit_price:price});
    if(discount) Object.assign(item,{kind:'discount',name:label('Discount','Reducere')});
    setRows([...rows.slice(0,next),item,...rows.slice(next)]);
    setEditing(next);
    requestAnimationFrame(()=>{jump(next);list.current?.children[next]?.querySelector(discount?'input[inputmode]':'input')?.focus()});
  }
  useEffect(()=>{if(error)heading.current?.scrollIntoView?.({block:'center'})},[error]);
  return <section style={{marginBlock:8,minWidth:0}}>
    <h2 ref={heading} tabIndex={-1}>{label('Check your receipt','Verifică bonul')}</h2>
    {error&&<p role="alert">{error}</p>}
    <div role="status" style={{padding:14,background:'rgba(80,140,233,.12)',borderRadius:16}}>
      <strong style={{fontSize:'1.18rem'}}>{diff>0?label('Missing ','Lipsesc '):diff<0?label('Over by ','În plus '):label('Difference ','Diferență ')}{fmt(Math.abs(diff))}</strong>
      <div>{label('Receipt','Bon')} {money(draft.total,draft.currency)} · {label('Items','Produse')} {fmt(Math.round(draft.total*100)-diff)}</div>
      {savings>0&&<div>{label('Discounts included','Reduceri incluse')} −{fmt(savings)}</div>}
      <p>{incomplete>=0&&(rows[incomplete].kind==='discount'||rows[incomplete].discount!=null)?
        label('Check the discount and price on line ','Verifică reducerea și prețul la rândul ')+(incomplete+1)+'.':
        valid?label('Totals match. Check the items before saving.','Totalurile coincid. Verifică produsele înainte de salvare.'):
        suspect>=0?label('Check the name, quantity and unit price on line ','Verifică denumirea, cantitatea și prețul unitar la rândul ')+(suspect+1)+'.':
        diff>0?label('Look for skipped rows, repeated purchases and bottle deposits. Check multipacks against the printed quantity.','Caută rânduri omise, produse repetate și garanții SGR. Verifică numărul de bucăți.'):
        label('Check for extra rows, incorrect quantities or a missed discount. Keep genuine repeats.','Verifică rândurile în plus, cantitățile și reducerile omise. Păstrează produsele repetate pe bon.')}</p>
      {target>=0&&<button type="button" onClick={()=>jump(target)}>{suspect>=0?label('Check line ','Verifică rândul '):label('Same amount on line ','Aceeași sumă la rândul ')}{target+1} · {rows[target].name.slice(0,22)}</button>}
    </div>
    <div className="row wrap" style={{marginBlock:10}}>
      <button onClick={()=>setPhoto(!showPhoto)} aria-expanded={showPhoto}>{showPhoto?label('Hide original','Ascunde bonul'):label('View original','Vezi bonul')}</button>
      <button disabled={busy||rows.length>=300} onClick={()=>add()}>+ {label('Add item','Adaugă produs')}</button>
      <button type="button" disabled={busy||rows.length>=300} onClick={()=>add('',rows.length,true)}>+ {label('Add discount','Adaugă reducere')}</button>
      {diff>0&&diff<1e9&&rows.length<300&&incomplete<0&&
        <button type="button" disabled={busy} onClick={()=>add(String(diff/100))}>
          + {label('Add missing item for ','Adaugă produs lipsă de ')}{fmt(diff)}
        </button>}
    </div>
    <div hidden={!showPhoto}>
      {pdf?(showPhoto&&<iframe title={label('Original','Bon')} src={preview} style={{width:'100%',height:'30dvh'}}/>):
        <ReceiptPhoto preview={preview} label={label}/>}
    </div>
    {editing!=null&&<div style={{display:'grid',gridTemplateColumns:'minmax(0,1fr) auto minmax(0,1fr)',gap:5,alignItems:'center',marginBlock:6}}>
      {[-1,0,1].map(offset=>{
        const i=editing+offset,near=rows[i];
        if(!offset)return <strong key={offset}>{editing+1} / {rows.length}</strong>;
        return <button key={offset} type="button" disabled={!near||busy} onClick={()=>jump(i)}
          style={{padding:5,minWidth:0,whiteSpace:'normal'}}>
          {offset<0?label('‹ Previous','‹ Anterior'):label('Next ›','Următor ›')}
          {near&&<small style={{display:'block',overflow:'hidden',textOverflow:'ellipsis',whiteSpace:'nowrap'}}>{near.name}</small>}
          {near&&<small style={{display:'block'}}>{amount(near)?fmt(amount(near)):'—'}</small>}
        </button>
      })}
    </div>}
    <div ref={list} style={{maxHeight:'42dvh',overflowY:'auto',paddingRight:4}}>
    {rows.map((row,i)=><div key={i} style={{padding:10,borderBottom:'1px solid #8797ae55',background:i===target?'rgba(234,160,40,.15)':undefined}}>
      <button type="button" aria-expanded={editing===i}
        style={{width:'100%',display:'flex',justifyContent:'space-between',gap:8,textAlign:'left',whiteSpace:'normal'}}
        onClick={()=>editing===i?setEditing(null):jump(i)}>
        <span style={{minWidth:0,overflowWrap:'anywhere'}}>{i+1}. {row.name.trim()||label('New item','Produs nou')}
          <small style={{display:'block'}}>{row.kind==='discount'?label('Whole receipt','Tot bonul'):<>{row.quantity} × {row.unit_price||'—'}
            {row.discount!=null&&<> − {row.discount||'…'}</>}
            {row.included>0&&!row.edited&&<> · {label('Already included','Deja inclusă')} −{fmt(row.included)}</>}
          </>}</small>
        </span>
        <span style={{flexShrink:0,textAlign:'right'}}>{amount(row)?fmt(amount(row)):'—'}
          <small style={{display:'block'}}>{editing===i?label('Close','Închide'):label('Edit','Modifică')}</small>
        </span>
      </button>
      {editing===i&&<>
      <label>{row.kind==='discount'?label('Receipt discount','Reducere pe bon'):label('Item','Produs')} {i+1}
        <input style={{width:'100%'}} disabled={busy} maxLength={255} onBlur={e=>change(i,'name',cleanName(e.target.value))} value={row.name} onChange={e=>change(i,'name',e.target.value)}/>
      </label>
      <div style={{display:'grid',gridTemplateColumns:row.kind==='discount'?'1fr':'minmax(0,2fr) minmax(0,3fr)',gap:8,marginBlock:8}}>
        {['quantity','unit_price'].map((key,j)=>row.kind==='discount'&&!j?null:<label key={key} style={{minWidth:0}}>
          {row.kind==='discount'?label('Amount','Valoare')+' ('+draft.currency+')':j?label('Unit price','Preț unitar'):label('Qty','Cantitate')}
          <input style={{width:'100%',minWidth:0}} disabled={busy} inputMode="decimal" autoComplete="off" placeholder={j?'12':'1'}
            onFocus={e=>e.target.select()} onBlur={e=>change(i,key,decimal(e.target.value))} value={row[key]} onChange={e=>change(i,key,e.target.value)}/>
        </label>)}
      </div>
      {row.kind!=='discount'&&(row.discount==null?
        <button type="button" disabled={busy} onClick={()=>change(i,'discount','')}>+ {label('Item discount','Reducere pe produs')}</button>:
        <div className="row wrap">
          <label>{label('Discount for this line','Reducere pe rând')} ({draft.currency})
            <input disabled={busy} inputMode="decimal" placeholder="0.00" value={row.discount}
              onChange={e=>change(i,'discount',e.target.value)}/>
          </label>
          <button type="button" disabled={busy} onClick={()=>change(i,'discount',null)}>{label('Remove discount','Elimină reducerea')}</button>
          {!amount(row)&&<small role="alert">{label('Enter a positive discount below the line total.','Introdu o reducere pozitivă sub totalul rândului.')}</small>}
        </div>)}
      <div className="row wrap" style={{justifyContent:'space-between'}}>
        <strong>{amount(row)?fmt(amount(row)):'—'}</strong>
        {row.detected!=null&&amount(row)!==Math.round(row.detected*100)&&<small>{label('Scanned','Scanat')} {money(row.detected,draft.currency)}</small>}
        {!amount(row)&&row.discount==null&&<small role="alert">{label('Use positive values, e.g. 12 or 12.5','Introdu valori pozitive, de ex. 12 sau 12,5')}</small>}
        <button type="button" disabled={busy||rows.length>=300} onClick={()=>add('',i)}>{label('+ Before','+ Înainte')}</button>
        <button type="button" disabled={busy||rows.length>=300} onClick={()=>add('',i+1)}>{label('+ After','+ După')}</button>
        <button disabled={busy} onClick={()=>{setEditing(null);setRows(rows.filter((_,j)=>i!==j))}}>{label('Remove','Elimină')}</button>
      </div>
      </>}
    </div>)}
    </div>
    <p className="muted">{label('Nothing saved yet. Review within 30 minutes.','Bonul nu a fost salvat. Verifică în 30 de minute.')}</p>
    <button className="primary full" disabled={!valid||busy} onClick={()=>submit({token:draft.token,items:rows.map(reviewItem)})}>{busy?label('Saving…','Se salvează…'):label('Save reviewed receipt','Salvează bonul verificat')}</button>
    <button disabled={busy} onClick={cancel}>{label('Discard changes','Renunță la modificări')}</button>
  </section>
}
