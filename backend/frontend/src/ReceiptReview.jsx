import React, {useEffect, useRef, useState} from 'react';
import {getLanguage} from './i18n';
import {money} from './api';

function draftRow(row={}) {
  const quantity=String(row.quantity || 1);
  const unit_price=row.unit_price == null ?
    (row.total_price ? (row.total_price/Number(quantity)).toFixed(2) : '') :
    Number(row.unit_price).toFixed(2);
  return {name:row.name || '',quantity,unit_price,detected:row.total_price};
}

function amount(row) {
  const qty=row.quantity.replace(',','.'), price=row.unit_price.replace(',','.');
  if(!/^\d{1,5}(\.\d{1,3})?$/.test(qty)||!/^\d{1,7}(\.\d{1,2})?$/.test(price))return 0;
  return Math.round(Math.round(Number(qty)*1000)*Math.round(Number(price)*100)/1000);
}

export default function ReceiptReview({draft,busy,submit,cancel}) {
  const label=(en,ro)=>getLanguage()==='ro'?ro:en;
  const [rows,setRows]=useState(()=>draft.items.length?draft.items.map(draftRow):[draftRow()]);
  const heading=useRef(null);
  useEffect(()=>{heading.current?.focus({preventScroll:true});heading.current?.scrollIntoView({block:'center'})},[]);
  const diff=Math.round(draft.total*100)-rows.reduce((sum,row)=>sum+amount(row),0);
  const valid=rows.length>0&&diff===0&&rows.every(row=>row.name.trim()&&amount(row)>0);
  const fmt=c=>money(c/100,draft.currency);
  const change=(i,key,value)=>setRows(old=>old.map((r,j)=>i===j?{...r,[key]:value}:r));
  return <section style={{marginBlock:16,minWidth:0}}>
    <h3 ref={heading} tabIndex={-1}>{label('Review items','Verifică produsele')}</h3>
    <p>{label('Check the photo above. Edit quantities and unit prices or add missing lines. The total must match before saving.', 'Verifică fotografia de mai sus. Corectează cantitățile și prețurile unitare sau adaugă produsele lipsă. Totalul trebuie să coincidă înainte de salvare.')}</p>
    <p className="muted">{label('This review expires in 30 minutes.','Verificarea expiră în 30 de minute.')}</p>
    <div style={{maxHeight:'48dvh',overflowY:'auto',paddingRight:4}}>
    {rows.map((row,i)=><div key={i} style={{paddingBlock:12,borderBottom:'1px solid #8797ae55'}}>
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
    <button disabled={busy||rows.length>=300} onClick={e=>{const box=e.currentTarget.parentElement;setRows([...rows,draftRow()]);requestAnimationFrame(()=>box.scrollTop=box.scrollHeight)}}>+ {label('Add item','Adaugă produs')}</button>
    </div>
    <p role="status">{label('Receipt','Bon')} {money(draft.total,draft.currency)} · {label('Items','Produse')} {fmt(Math.round(draft.total*100)-diff)}<br/>
      <strong>{diff>0?label('Missing ','Lipsesc '):diff<0?label('Over by ','În plus '):label('Difference ','Diferență ')}{fmt(Math.abs(diff))}</strong>
    </p>
    <button className="primary full" disabled={!valid||busy} onClick={()=>submit({token:draft.token,items:rows.map(({name,quantity,unit_price})=>({name,quantity,unit_price}))})}>{label('Save reviewed receipt','Salvează bonul verificat')}</button>
    <button disabled={busy} onClick={cancel}>{label('Discard changes','Renunță la modificări')}</button>
  </section>
}
