import {ShareItem,Initial} from './Pocket';
import { t } from "./i18n";
import React, { useState, useEffect, useRef } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { Users, Share2, Copy, Minus, Plus, Check, CheckCircle2, ArrowRight, ClipboardList, ExternalLink, MessageCircle, ReceiptText, UserRoundX } from 'lucide-react';
import ItemSwipeGesture from './ItemSwipeGesture';
import { request, send, money, copy } from './api';
import { useApp, useLoad, Title, Panel, Field, Spinner, Message, Badge } from './common';
import RoundTable, { ClosedBillNotice, BillJourneySummary } from './professional/RoundTable';
import InviteDialog from './professional/InviteDialog';
import RemoveParticipantDialog from './professional/RemoveParticipantDialog';
import './remove-participant.css';
import PaymentConfirmation from './PaymentConfirmation';
import {participantColors, participantStyle, itemShareGradient} from './participant-colors';
import './payment-confirmation.css';
import { BillSummaryStrip, BillFlowNav, itemAllocationState } from './professional/CorePages';
const CORE_V7140=import.meta.env.VITE_PRUVS_CORE_V7140_ENABLED==='true';
export function Join() {
  const {
      token
    } = useParams(),
    nav = useNavigate();
  const {
    data,
    error,
    loading
  } = useLoad(() => request('/bills/' + encodeURIComponent(token) + '/invite'), [token]);
  const [params] = useSearchParams();
  const autoJoin = params.get('autojoin') === '1';
  const attemptedAutoJoin = useRef(false);
  const [busy, setBusy] = useState(false),
    [err, setError] = useState('');
  async function enterBill() {
    if (!data || busy) return;
    setBusy(true);
    setError('');
    try {
      if (!data.joined && !data.is_owner) await send('/bills/' + encodeURIComponent(token) + '/join');
      nav('/bill/' + encodeURIComponent(token), { replace: true });
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  // Only after an explicit invitation followed by authentication; a simple visit
  // to the invitation page by an already signed-in user still offers Join first.
  useEffect(() => {
    if (!autoJoin || !data || loading || error || attemptedAutoJoin.current) return;
    attemptedAutoJoin.current = true;
    void enterBill();
  }, [autoJoin, data, loading, error]);
  return <><Title eyebrow={t("YOU'RE INVITED" )} title={t("Share the moment. Split the bill." )} />{loading ? <Spinner /> : error ? <Panel><h2>{t('Invitation unavailable')}</h2><p role="alert">{t(error)}</p><p>{t('Ask the bill owner for a current invitation, or return to Pruvs.')}</p><Link className="secondary" to="/">{t('Back to Pruvs')}</Link></Panel> : data && <Panel><Users size={36} /><h2>{t('Split')} · {data.source_name}</h2><p>{data.owner} · {t("Sign in with your own account and select the items you enjoyed.")}</p><Badge>{t(data.status)}</Badge>{err && <p role="alert">{t(err)}</p>}<div className="row"><button className="primary" disabled={busy} onClick={enterBill}>{busy ? 'Opening your bill…' : data.joined || data.is_owner ? t("Open your bill") : t("Join bill")}</button></div></Panel>}</>;
}
function HoldAddQuantity({item,own,max,step,disabled,onSelect}){
 return <span className="pruvs-v7150-hold-wrap"><button type="button" disabled={disabled} aria-label={t('Add one')+' '+item.name} title={t("Add one item")} onClick={()=>onSelect(Math.min(max,own+step))}><Plus size={15}/></button></span>;
}

export default function Bill() {
  const {
      token
    } = useParams(),
    {
      user, config
    } = useApp();
  const [data, setData] = useState(null),
    [error, setError] = useState(''),
    [live, setLive] = useState(t("Connecting")),
    [busy, setBusy] = useState(false),
    [notice, setNotice] = useState(''),
    [removeTarget, setRemoveTarget] = useState(null),
    [removeError, setRemoveError] = useState(''),
    [share, setShare] = useState(false),
    [tip, setTip] = useState({
      mode: 'none',
      value: 0
    }),
    [people, setPeople] = useState(2),
    [targetCurrency,setTargetCurrency]=useState('RON'),
    [fxProvider,setFxProvider]=useState('bnr'),[fxOpen,setFxOpen]=useState(false),
    [manualRate,setManualRate]=useState(''),[useManualRate,setUseManualRate]=useState(false),
    [fxPreview,setFxPreview]=useState(null),[fxError,setFxError]=useState(''),[paymentProfiles,setPaymentProfiles]=useState([]),[paymentProfileId,setPaymentProfileId]=useState(''),
    [paymentHistory,setPaymentHistory]=useState([]),[paymentHistoryError,setPaymentHistoryError]=useState(''),[paymentHistoryRevision,setPaymentHistoryRevision]=useState(0),[assignTarget,setAssignTarget]=useState('');
  const [unassigned,setUnassigned]=useState(false);
  const [shareBusy,setShareBusy]=useState(false),[renewRequired,setRenewRequired]=useState(false),[shareError,setShareError]=useState('');
  async function openInvitation(){
    if(shareBusy)return;
    setShareBusy(true);setShareError('');setRenewRequired(false);
    try{
      const invite=await request('/bills/'+encodeURIComponent(token)+'/invite');
      if(invite.invitation_current===false){
        if(invite.is_owner&&invite.status==='open')setRenewRequired(true);
        else setShareError(t('This invitation has expired. Ask the bill owner for a current invitation.'));
      }else setShare(true);
    }catch(e){setShareError(e.message)}finally{setShareBusy(false)}
  }
  async function renewInvitation(){
    if(shareBusy)return;
    setShareBusy(true);setShareError('');
    try{await send('/bills/'+encodeURIComponent(token)+'/invite/renew');setRenewRequired(false);setShare(true)}
    catch(e){setShareError(e.message)}finally{setShareBusy(false)}
  }
  const colors = participantColors(data?.participants || []);
  const [searchParams, setSearchParams] = useSearchParams();
  const requested = searchParams.get('view');
  // The summary is a route-driven step, not content below item selection.
  const section = requested === 'summary' ? 'summary' : requested === 'people' ? 'people' : 'items';
  const chooseSection = next => setSearchParams(current => {const params=new URLSearchParams(current);params.set('view',next);return params;});
  // Each step replaces the preceding view and starts at the top of the screen.
  useEffect(() => {
    document.documentElement.scrollTop = 0;
    document.body.scrollTop = 0;
  }, [section]);
  const saving = useRef(false);
  function openCurrency(){const current=data.currency_reference;setFxProvider(current?.provider||'bnr');setTargetCurrency(current?.target||'RON');setUseManualRate(!!current?.manual);setManualRate(current?.manual?current.rate:'');setFxPreview(null);setFxError('');setFxOpen(true)}
  async function previewCurrency(){setFxError('');try{const query=new URLSearchParams({base:data.currency,target:targetCurrency,amount:'1',provider:fxProvider,...(useManualRate?{manual_rate:manualRate}:{})});setFxPreview(await request('/fx/quote?'+query))}catch(e){setFxError(e.message)}}
  async function saveCurrency(){setFxError('');setBusy(true);try{setData(await send('/bills/'+token+'/currency-reference',{target:targetCurrency,provider:fxProvider,manual_rate:useManualRate?manualRate:null},'PUT'));setFxOpen(false)}catch(e){setFxError(e.message)}finally{setBusy(false)}}
  useEffect(()=>{request('/account/payment-profiles').then(setPaymentProfiles).catch(()=>{})},[]);
  const paymentStateSignature = data?.participants?.map(p => `${p.participant_id}:${p.payment_status}:${p.paid_at || ''}:${p.received_at || ''}`).join('|') || '';
  useEffect(() => {
    if (!data) return;
    let active = true;
    request('/bills/' + encodeURIComponent(token) + '/payment-history')
      .then(result => { if (active) { setPaymentHistory(result.events || []); setPaymentHistoryError(''); } })
      .catch(err => { if (active) setPaymentHistoryError(err.message || 'Could not load payment history.'); });
    return () => { active = false; };
  }, [token, data?.status, paymentHistoryRevision, paymentStateSignature]);
  useEffect(() => {
    let active = true,
      ws,
      timer,
      retryCount = 0;
    async function load() {
      try {
        const r = await request('/bills/' + token);
        if (active) {
          setData(r);
          setTip({
            mode: r.tip_mode,
            value: r.tip_value
          });
          setPeople(r.expected_participants_count);
        }
      } catch (e) {
        if (active) setError(e.message);
      }
    }
    load();
    function connect() {
      if (!active) return;
      ws = new WebSocket(`${location.protocol === 'https:' ? 'wss:' : 'ws:'}//${location.host}/api/v1/live/${encodeURIComponent(token)}`);
      ws.onopen = () => {
        retryCount = 0;
        if (active) setLive(t("Live"));
        if (ws?.readyState === WebSocket.OPEN) {
          ws.send(JSON.stringify({ type: 'visibility', hidden: document.hidden }));
        }
      };
      ws.onmessage = e => {
        let value;
        try { value = JSON.parse(e.data); } catch { return; }
        if (active && !saving.current && value && typeof value === 'object' && value.type !== 'heartbeat') {
          setData(value);
        }
      };
      ws.onclose = e => {
        if (!active) return;
        setLive(e.code === 1008 ? t("Sign in again") : t("Reconnecting"));
        if (e.code === 1008) { setData(null); setError(t('You no longer have access to this bill.')); }
        if (e.code !== 1008) {
          // Bounded exponential backoff reduces reconnect storms during outages.
          const delay = Math.min(30000, 1500 * (2 ** Math.min(retryCount++, 5)));
          timer = setTimeout(connect, delay + Math.floor(Math.random() * 500));
        }
      };
      ws.onerror = () => ws.close();
    }
    const reportVisibility = () => {
      if (ws?.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify({ type: 'visibility', hidden: document.hidden }));
      }
    };
    document.addEventListener('visibilitychange', reportVisibility);
    connect();
    return () => {
      active = false;
      document.removeEventListener('visibilitychange', reportVisibility);
      clearTimeout(timer);
      ws?.close();
    };
  }, [token]);
  async function act(action, body = {}) {
    if (saving.current) return;
    saving.current = true;
    setBusy(true);
    setError('');
    try {
      setData(await send('/bills/' + token + '/action/' + action, body));
      setPaymentHistoryRevision(current => current + 1);
    } catch (e) {
      setError(e.message);
    } finally {
      saving.current = false;
      setBusy(false);
    }
  }
  async function applyAllocation(operation,params={}){
    if(saving.current||!CORE_V7140)return;
    saving.current=true;setBusy(true);setError('');
    try{
      const r=await send('/bills/'+encodeURIComponent(token)+'/allocation/'+operation,
        {...params,expected_revision:data.allocation_revision??0});
      setData(r);
    }catch(e){setError(e.message);try{setData(await request('/bills/'+encodeURIComponent(token)))}catch{}}
    finally{saving.current=false;setBusy(false)}
  }
  async function nextToSummary() {
    if (!data || saving.current) return;
    const isOwner = data.owner_user_id === user.id;
    const own = data.participants.find(p => p.participant_id === data.my_participant_id);
    if (!isOwner && data.status === 'open' && !own?.selection_confirmed_at) {
      if (!own?.items_count) {
        setError('Select at least one item before confirming your choices.');
        return;
      }
      saving.current = true;
      setBusy(true);
      setError('');
      try {
        setData(await send('/bills/' + encodeURIComponent(token) + '/selection/complete'));
        setNotice('Your item selection was confirmed to the bill owner. This is not a payment.');
      } catch (e) {
        setError(e.message || 'Unable to confirm your selected items.');
        return;
      } finally {
        saving.current = false;
        setBusy(false);
      }
    }
    chooseSection('summary');
  }
  async function select(item, quantity) {
    if (saving.current) return;
    const snapshot = data;
    const pid = data.my_participant_id;
    const quantities = Object.fromEntries(data.items.map(i => [i.item_id, i.assignments.filter(a => a.participant_id === pid).reduce((n, a) => n + a.quantity, 0)]));
    quantities[item.item_id] = quantity;
    saving.current = true;
    setBusy(true);
    setError('');
    try {
      setData(await send('/bills/' + token + '/selection', {
        quantities,
        ...(CORE_V7140?{expected_revision:data.allocation_revision??0}:{})
      }, 'PUT'));
    } catch (e) {
      setError(e.message);
      setData(snapshot);
      try {
        setData(await request('/bills/' + token));
      } catch {}
    } finally {
      saving.current = false;
      setBusy(false);
    }
  }
  async function confirmRemoval() {
    if (!removeTarget || saving.current || busy) return;
    saving.current = true;
    setBusy(true);
    setRemoveError('');
    try {
      const updated = await send('/bills/' + encodeURIComponent(token) + '/participants/' + removeTarget.participant_id, {}, 'DELETE');
      setData(updated);
      setNotice(t('Participant removed. Their selections are now available.'));
      setRemoveTarget(null);
      setPaymentHistoryRevision(value => value + 1);
    } catch (e) {
      setRemoveError(e.message);
    } finally {
      saving.current = false;
      setBusy(false);
    }
  }
  async function copied(value) {
    try {
      await copy(value);
      setNotice(t("Copied to clipboard."));
    } catch {
      setError(t("Clipboard unavailable. Select and copy the displayed text."));
    }
  }
  if (!data) return error ? <Message error={error} /> : <Spinner />;
  const mine = data.participants.find(p => p.participant_id === data.my_participant_id),
    owner = data.owner_user_id === user.id,
    settled = data.status !== 'open',
    link = location.origin + '/join/' + encodeURIComponent(token),
    payment = data.owner_payment_details, paymentLink = payment?.payment_link || payment?.revolut_payment_link, linkMethod = payment?.payment_link ? 'payment_link' : 'revolut';
  return <><header className="core-bill-page-header"><span className="core-bill-page-icon" aria-hidden="true"><ReceiptText size={23}/></span><div className="core-bill-page-title"><h1>{data.source_name||t('Receipt')}</h1><div className="core-bill-page-meta"><span><span className={'live-dot ' + (live === t("Live") ? 'connected' : '')} />{live}</span><span><Users size={14} aria-hidden="true"/>{data.joined_participants_count}/{data.expected_participants_count} {t("people")}</span><Badge>{t(settled?'Closed':data.remaining_total>0?(data.assigned_total>0?'In progress':'Draft'):'Ready to review')}</Badge></div></div><button type="button" className="core-bill-share-button" aria-label={t("Share bill")} title={t("Share bill")} disabled={shareBusy} onClick={openInvitation}><Share2 size={18}/></button></header>{error && <Message error={error} />} {notice && <Message>{notice}</Message>}{shareError&&<Panel><p role="alert">{t(shareError)}</p><button type="button" className="secondary" onClick={()=>setShareError('')}>{t('Done')}</button></Panel>}{renewRequired&&<Panel title={t('Renew invitation')}><p>{t('This invitation has expired. Renew it for seven days? Previously shared links to this bill will work again for eligible participants.')}</p><div className="row"><button type="button" className="primary" disabled={shareBusy} onClick={renewInvitation}>{t('Renew invitation')}</button><button type="button" className="secondary" disabled={shareBusy} onClick={()=>setRenewRequired(false)}>{t('Cancel')}</button></div></Panel>}
 <div className="pruvs-floating-bill-overview" role="region" aria-label={t("Always-visible shared bill overview" )}><BillSummaryStrip data={data} mine={mine} currency={data.currency} /></div>
 <BillFlowNav active={section} onChange={chooseSection} />
 {CORE_V7140&&owner&&section==='items'&&<Panel className="pruvs-v7150-allocation-panel" title={t("How to divide this bill")}>
   <div className="pruvs-split-mode-actions" role="group" aria-label={t("Choose how to split this bill")}>
     <button type="button" className={'pruvs-split-mode-card '+(data.allocation_mode==='items'?'is-selected':'')} aria-pressed={data.allocation_mode==='items'} disabled={busy||settled||data.allocation_mode==='items'} onClick={()=>applyAllocation('items')}>
       <span className="pruvs-split-choice-icon"><ClipboardList size={20}/></span><span><strong>{t("Choose items")}</strong><small>{t("Each person selects what they ordered")}</small></span><CheckCircle2 className="pruvs-split-choice-check" size={18}/>
     </button>
     <button type="button" className={'pruvs-split-mode-card '+(data.allocation_mode==='equal'?'is-selected':'')} aria-pressed={data.allocation_mode==='equal'} disabled={busy||settled||data.allocation_mode==='equal'||data.joined_participants_count!==data.expected_participants_count||data.joined_participants_count<2} onClick={()=>{
       if(window.confirm(t('Replace the current selections with an equal split? You can restore them afterwards.')))applyAllocation('equal')
     }}>
       <span className="pruvs-split-choice-icon"><Users size={20}/></span><span><strong>{t("Split equally")}</strong><small>{t("Divide the total evenly between everyone")}</small></span><CheckCircle2 className="pruvs-split-choice-check" size={18}/>
     </button>
   </div>{(data.joined_participants_count!==data.expected_participants_count||data.joined_participants_count<2)&&<p className="pruvs-split-help"><Users size={15}/> {t("Everyone needs to join before an equal split is available (")}{data.joined_participants_count} {t("of")} {data.expected_participants_count} {t("joined).")}</p>}
   <details className="pruvs-advanced-allocation"><summary><span><ClipboardList size={15}/> {t("More allocation options")}</span></summary><div className="pruvs-v7150-assign-all"><label htmlFor="pruvs-assign-everything">{t("Assign all items to one person")}</label><select id="pruvs-assign-everything" disabled={busy||settled||data.allocation_mode==='equal'} value={assignTarget||String(data.participants?.[0]?.participant_id||'')} onChange={e=>setAssignTarget(e.target.value)}>{data.participants.map(p=><option key={p.participant_id} value={p.participant_id}>{p.display_name}{p.participant_id===data.my_participant_id?' (you)':''}</option>)}</select><button className="secondary" type="button" disabled={busy||settled||data.allocation_mode==='equal'||!data.participants.length} onClick={()=>{const pid=Number(assignTarget||data.participants[0]?.participant_id);const participant=data.participants.find(p=>p.participant_id===pid);if(participant&&window.confirm('Assign all items to '+participant.display_name+' and replace existing selections?'))applyAllocation('assign-all',{participant_id:pid})}}>{t("Apply to all")}</button></div></details>
 </Panel>}
 <InviteDialog open={share} onClose={() => setShare(false)} shareUrl={link} billName={data.source_name || 'Shared bill'} onCopied={copied} seatsFull={data.joined_participants_count >= data.expected_participants_count} />
 <RemoveParticipantDialog participant={removeTarget} busy={busy} error={removeError} onCancel={() => { if (!busy) {setRemoveTarget(null);setRemoveError('');} }} onConfirm={confirmRemoval} />
 {section==='people'&&<section id="core-bill-people" className="bill-workspace-people">
   <Panel title={t("People at the table" )}>

     <RoundTable participants={data.participants} myParticipantId={data.my_participant_id} expectedCount={data.expected_participants_count} currency={data.currency} status={data.status} onInvite={openInvitation}/>
     <div className="bill-message-list" aria-label={t("Contact participants" )}>
       {data.participants.filter(p=>p.participant_id!==data.my_participant_id).map(p=>{
         const phone=String(p.phone_number||'').replace(/\D/g,'');
         const message=`Hi ${p.display_name||'there'}, here's our Pruvs bill: ${link}`;
         return <div key={p.participant_id} className="bill-contact-row">
           <Initial name={p.display_name}/><div className="grow"><strong>{p.display_name}</strong><small>{money(p.total,data.currency)} · {p.payment_status==='received'?t('Owner confirmed receipt'):p.payment_status==='paid'?t('Payment reported'):t('Awaiting payment')}</small></div>
           {phone?<a className="secondary" href={'https://wa.me/'+phone+'?text='+encodeURIComponent(message)} target="_blank" rel="noreferrer"><MessageCircle size={16}/> {t("WhatsApp")}</a>:<button className="secondary" onClick={()=>copied(message)}><Copy size={16}/> {t("Copy message")}</button>}
           {phone&&<a className="secondary" href={'sms:'+phone+'?body='+encodeURIComponent(message)}>{t("SMS")}</a>}
           {owner&&p.user_id&&<button disabled={busy || p.payment_status==='received'} onClick={()=>act('remind',{participant_id:p.participant_id})}>{t("Send reminder")}</button>}
           {owner && !settled && (!CORE_V7140||data.allocation_mode!=='equal') && p.role !== 'owner' && <button type="button" className="pruvs-remove-trigger" disabled={busy || (p.payment_status || 'unpaid') !== 'unpaid'} title={(p.payment_status || 'unpaid') !== 'unpaid' ? t('Resolve payment activity before removing this participant.') : undefined} onClick={() => {setRemoveTarget(p);setRemoveError('')}}><UserRoundX size={16} />{t('Remove participant')}</button>}
         </div>;
       })}
     </div>
     <button type="button" className="primary full" onClick={()=>chooseSection('items')}>{t('Select items')} <ArrowRight size={18}/></button>
   </Panel>
 </section>}
 <div className="two-column bill-layout v22-bill-layout">{section==='items'&&<div id="core-bill-items"><Panel title={t("Pick what you enjoyed")}>{data.items.length>5&&data.allocation_mode!=='equal'&&<button type="button" aria-pressed={unassigned} onClick={()=>setUnassigned(!unassigned)}>{t(unassigned?'Show all items':'Only unassigned')} · {data.items.filter(i=>i.remaining_quantity>0).length}</button>}
 {data.items.filter(i=>!unassigned||data.items.length<=5||data.allocation_mode==='equal'||i.remaining_quantity>0).map(item => {
          const {own, max, unavailable, selectedByMe, fullyAllocated, step} = itemAllocationState(item, data.my_participant_id);
          const colorGradient = itemShareGradient(item, colors);
          return <ItemSwipeGesture key={item.item_id} item={item} own={own} max={max} step={step} disabled={settled||busy|| (CORE_V7140&&(item.shared_item||data.allocation_mode==='equal'))} onSelect={quantity=>select(item,quantity)} participantId={data.my_participant_id} colors={colors} className={'item ' + (unavailable ? 'unavailable ' : '') + (fullyAllocated ? 'is-fully-allocated ' : '') + (selectedByMe ? 'is-selected-by-me' : '')} style={colorGradient ? {'--item-share-background': colorGradient} : undefined}><div className="row between"><div className="grow"><strong>{item.name}</strong>{item.translated_name && item.translated_name !== item.name && <small>{item.translated_name}</small>}<small>{item.quantity} × {money(item.unit_price, data.currency)} · {item.remaining_quantity} {t("remaining")}</small>
 {CORE_V7140&&item.shared_item&&<small className="muted">{t("Shared among")} {item.assignments.length} {t("people; physical quantity remains")} {item.quantity}.</small>}{(selectedByMe || fullyAllocated) && <span className="bill-item-status" role="status"><Check size={14} aria-hidden="true"/>{t(fullyAllocated ? 'Fully allocated' : 'Selected by you')}</span>}</div><strong>{money(item.total_price, data.currency)}</strong></div><div className="row between wrap"><div className="assignment-tags">{item.assignments.map(a => <span key={a.assignment_id} className="badge participant-assignment" style={participantStyle(colors, a.participant_id)}>{a.assigned_to}{a.participant_id === mine.participant_id ? ' (' + t('you') + ')' : ''}: {CORE_V7140&&(item.shared_item||data.allocation_mode==='equal')?money(a.amount,data.currency):a.quantity}</span>)}</div><div className="quantity"><button aria-label={t('Remove')+' ' + item.name} disabled={settled || busy || (CORE_V7140&&(item.shared_item||data.allocation_mode==='equal')) || own <= 0} onClick={() => select(item, Math.max(0, own - step))}><Minus size={15} /></button><input aria-label={t('Your quantity for')+' ' + item.name} type="number" min="0" max={max} step={step} value={own} disabled={settled || busy || unavailable || (CORE_V7140&&(item.shared_item||data.allocation_mode==='equal'))} onChange={e => {
                  const n = Number(e.target.value);
                  if (Number.isFinite(n) && n >= 0 && n <= max) select(item, n);
                }} /><HoldAddQuantity item={item} own={own} max={max} step={step} disabled={settled || busy || own >= max || (CORE_V7140&&(item.shared_item||data.allocation_mode==='equal'))} onSelect={quantity=>select(item,quantity)}/></div>
  {CORE_V7140&&owner&&!settled&&data.allocation_mode!=='equal'&&<div className="row wrap">
   {!item.shared_item&&item.assignments.length===0&&data.joined_participants_count>=2&&
     <ShareItem item={item} currency={data.currency} people={data.participants} busy={busy}
       onApply={participant_ids=>applyAllocation('share',{item_id:item.item_id,participant_ids})}/>}
   {item.shared_item&&<button type="button" disabled={busy} onClick={()=>{
     if(window.confirm(t('Clear the shared allocations for this item?')))applyAllocation('unshare',{item_id:item.item_id})
   }}>{t("Undo shared item")}</button>}
 </div>}</div></ItemSwipeGesture>;
        })}</Panel>
 <div className="pruvs-next-summary">
   {mine?.selection_confirmed_at&&<strong>{t("Selection confirmed")}</strong>}
   <button type="button" className="primary" disabled={busy||(!owner&&!settled&&!mine?.items_count)} onClick={nextToSummary}>
      {t(busy?'Saving…':!owner&&!settled&&!mine?.selection_confirmed_at?'Confirm selection & Next':'Next · Summary & payment')} <ArrowRight size={17}/>
   </button>
 </div></div>}
 {section==='summary'&&<div className="pruvs-bill-summary-screen">
 <section id="core-bill-summary" className="bill-workspace-summary" aria-label={t("Summary and payment confirmation" )}><h2 className="bill-inline-summary-heading">{t("Summary & payment")}</h2>
   <BillJourneySummary data={data} isOwner={owner} onItems={()=>chooseSection("items")}/>
   {!owner&&<p className="pruvs-selection-summary-note" role="status">
     {mine?.selection_confirmed_at?'Selection confirmed to the bill owner.':'Your choices are still being selected or reviewed.'} {t("Payment is tracked separately once the owner settles the bill.")} </p>}
   {owner&&<div className="pruvs-selection-owner-panel" role="region" aria-label={t("Participant selection confirmations")}>
     <div className="row between wrap"><strong>{t("Selection confirmations")}</strong><strong>
        {data.participants.filter(p=>p.role!=='owner'&&p.selection_confirmed_at).length}/
        {data.participants.filter(p=>p.role!=='owner').length} {t("participants confirmed")} </strong></div>
     <p className="muted">{t("Participants confirm their item selection with Next. This does not report or verify payment.")}</p>
     <div className="pruvs-selection-owner-people">{data.participants.filter(p=>p.role!=='owner').map(p=>
       <div key={p.participant_id} className="pruvs-selection-person">
         <span><strong>{p.display_name}</strong><small>{p.items_count} {t(p.items_count===1?'item line':'item lines')} · {money(p.item_total,data.currency)}</small></span>
         <span className={'pruvs-selection-badge '+(p.selection_confirmed_at?'is-complete':'')}>
           {t(p.selection_confirmed_at?'Confirmed':p.items_count?'Selecting':'Not started')}
         </span>
       </div>)}</div>
     <p className="muted">{data.can_close?t('All items are assigned.'):data.close_block_reason}</p>
     <button type="button" className="secondary" onClick={()=>document.getElementById('core-bill-settle')?.scrollIntoView?.({block:'start',behavior:'smooth'})}> {t("View owner controls")} <ArrowRight size={16}/>
     </button>
   </div>}
   {settled&&<ClosedBillNotice canPay={!owner}/>}
 <div className="bill-summary-details" id="bill-journey-payment-details"><Panel title={t("Everyone's share")}><div className="row between wrap"><small>{data.currency_reference?`${data.currency_reference.manual?t('Manual rate'):data.currency_reference.provider.toUpperCase()} · 1 ${data.currency} = ${data.currency_reference.rate} ${data.currency_reference.target}${data.currency_reference.date?' · '+data.currency_reference.date:''}`:t('No currency reference set yet.')}</small></div>{data.currency_reference?.source_url&&<small><a href={data.currency_reference.source_url} target="_blank" rel="noreferrer">{t('Reference source')}</a></small>}{data.participants.map(p => <div className="participant pruvs-color-share" key={p.participant_id} style={participantStyle(colors, p.participant_id)}><div className="row between"><Initial name={p.display_name}/><div className="grow"><strong>{p.display_name}{p.user_id === user.id ? ' · ' + t('You') : ''}</strong><small>{t(p.role)} · {p.payment_status==='received'?t('Owner confirmed'):p.payment_status==='paid'?t('Payment reported'):t('Awaiting payment')} {p.payment_method ? '· ' + p.payment_method.replace('_', ' ') : ''}</small></div><strong>{data.currency_reference && Number.isFinite(Number(p.reference_total)) ? money(p.reference_total,data.currency_reference.target) : money(p.total, data.currency)}</strong></div>{data.currency_reference && <small>{t("Original share (settled in")} {data.currency}): {money(p.total,data.currency)}</small>}<small>{t("Items")} {money(p.item_total, data.currency)} {t("+ tip")} {money(p.tip_share, data.currency)}</small></div>)}{settled && !owner && <details className="pruvs-v7149-inline-pay"><summary>{t("Pay the bill owner")} · {money(mine.total,data.currency)}</summary><div className="pruvs-v7149-pay-body"><p>{t("Your amount:")} <strong>{money(mine.total, data.currency)}</strong></p><p className="muted">{t("Payment happens outside Pruvs. Marking paid is your confirmation, not bank verification.")}</p>{paymentLink && <a className="primary full" href={paymentLink} target="_blank" rel="noreferrer" onClick={() => act('payment', {
            method: linkMethod,
            paid: false
          })}>{t(payment?.payment_link?'Open payment link':'Open Revolut')} <ExternalLink size={17} /></a>}{payment?.iban && <details open><summary>{t("Use bank transfer")}</summary>{[[t("Recipient"), payment.recipient_name], ['IBAN', payment.iban], [t("Bank"), payment.bank_name], ['BIC', payment.bic], [t("Reference"), payment.payment_note]].filter(([, v]) => v).map(([k, v]) => <div key={k} className="bank-field"><small>{k}</small><span>{v}</span><button aria-label={'Copy ' + k} onClick={() => copied(v)}><Copy size={15} /></button></div>)}</details>}{!payment?.iban && !paymentLink && <p>{t("The owner has not added payment details yet.")}</p>}<div className="row wrap"><button disabled={busy || ['paid','received'].includes(mine.payment_status)} aria-pressed={mine.payment_status === 'paid' && mine.payment_method === 'bank_transfer'} className={mine.payment_status === 'paid' && mine.payment_method === 'bank_transfer' ? 'paid-choice' : ''} onClick={() => act('payment', {
              method: 'bank_transfer',
              paid: true
            })}>{mine.payment_status === 'paid' && mine.payment_method === 'bank_transfer' && <Check size={16} />}{t("I paid by bank transfer")}</button><button disabled={busy || ['paid','received'].includes(mine.payment_status)} aria-pressed={mine.payment_status === 'paid' && mine.payment_method === linkMethod} className={mine.payment_status === 'paid' && mine.payment_method === linkMethod ? 'paid-choice' : ''} onClick={() => act('payment', {
              method: linkMethod,
              paid: true
            })}>{mine.payment_status === 'paid' && mine.payment_method === linkMethod && <Check size={16} />}{t(payment?.payment_link?'I paid via payment link':'I paid by Revolut')}</button><button disabled={busy || ['paid','received'].includes(mine.payment_status)} aria-pressed={mine.payment_status === 'paid' && mine.payment_method === 'cash'} onClick={() => act('payment', {method:'cash',paid:true})}>{t("I paid in cash")}</button></div>{mine.payment_status === 'paid' && <p className="muted">{t("To change the payment method, withdraw the current report first.")}</p>}</div></details>}
   <PaymentConfirmation data={data} isOwner={owner} isBusy={busy} onAction={act} history={paymentHistory} historyError={paymentHistoryError} onRefresh={() => setPaymentHistoryRevision(current => current + 1)} />
 </Panel>
 {owner && <div id="core-bill-settle"><Panel title={t("Owner controls")}><div className="pruvs-v7150-owner-currency"><div><strong>{t("Currency reference")}</strong><small>{data.currency_reference?`1 ${data.currency} = ${data.currency_reference.rate} ${data.currency_reference.target}`:t('Optional conversion reference · original amounts stay unchanged')}</small></div><button type="button" className="secondary" onClick={openCurrency}>{t("Set currency")}</button></div>{!settled ? <><details className="tip-details"><summary>{t("Tip")} · {money(data.tip_total||0,data.currency)}</summary><div className="form-grid"><Field label={t("Tip type")}><select value={tip.mode} onChange={e => setTip({
                  ...tip,
                  mode: e.target.value
                })}><option value="none">{t("No tip")}</option><option value="percent">{t("Percentage")}</option><option value="fixed">{t("Fixed amount")}</option></select></Field><Field label={t("Tip value")} type="number" min="0" max={tip.mode === 'percent' ? 100 : undefined} value={tip.value} onChange={e => setTip({
                ...tip,
                value: Number(e.target.value)
              })} /></div><button disabled={busy} onClick={() => act('tip', tip)}>{t("Save tip")}</button></details><div className="people-action"><Field label={t("People")} type="number" min={data.joined_participants_count} max="20" value={people} onChange={e => setPeople(Number(e.target.value))} /><button disabled={busy||(CORE_V7140&&data.allocation_mode==='equal')} onClick={() => act('people', {
                people
              })}>{t("Update")}</button></div><Field label={t('Receive payment with')}><select value={paymentProfileId} disabled={!paymentProfiles.length} onChange={e=>setPaymentProfileId(e.target.value)}><option value="">{paymentProfiles.length?t('Default')+' · '+paymentProfiles[0].label:t('No payment profiles yet')}</option>{paymentProfiles.slice(1).map(profile=><option key={profile.id} value={profile.id}>{profile.label} · {profile.bank_name||'Link'}</option>)}</select></Field>{!paymentProfiles.length&&<p className="muted">{t('Add a payment profile under Account before closing this bill.')} <Link to="/account#account-payments">{t('Manage payment profiles')}</Link></p>}<button className="primary full" disabled={busy || !data.can_close || !paymentProfiles.length} onClick={() => act('settle',{payment_profile_id:paymentProfileId?Number(paymentProfileId):null})}>{t("Settle bill")} <Check size={17} /></button>{!data.can_close && <p className="muted">{data.close_block_reason}</p>}</> : <><p>{t("Reopening allows selections to change and resets payment status.")}</p><button disabled={busy} onClick={() => {
              if (confirm(t("Reopen and reset all current payment confirmations? This does not undo any bank transfers."))) act('reopen');
            }}>{t("Reopen bill")}</button></>}</Panel></div>}
 {fxOpen&&<div className="currency-dialog-backdrop" onClick={()=>setFxOpen(false)}><section className="currency-dialog pruvs-v7150-currency-dialog" role="dialog" aria-modal="true" aria-label={t('Currency setup')} onClick={e=>e.stopPropagation()}><h2>{t("Currency reference")}</h2><p className="muted">{t('The reference is calculated from each participant’s share including tip. The original payment amount stays in the bill currency.')}</p><div className="form-grid"><Field label={t('Reference source')}><select value={fxProvider} onChange={e=>{setFxProvider(e.target.value);setFxPreview(null)}}><option value="bnr">{t("BNR")}</option><option value="ecb">{t("ECB")}</option></select></Field><Field label={t('Reference currency')}><select value={targetCurrency} onChange={e=>{setTargetCurrency(e.target.value);setFxPreview(null)}}>{[...new Set([data.currency,...Object.keys(config?.currencies||{}),'RON','EUR','USD','GBP','CHF'])].map(code=><option key={code} value={code}>{code}</option>)}</select></Field></div><label className="check"><input type="checkbox" checked={useManualRate} onChange={e=>{setUseManualRate(e.target.checked);setFxPreview(null)}}/><span>{t('Use a manual rate instead of the published rate')}</span></label>{useManualRate&&<Field label={`1 ${data.currency} = ${targetCurrency}`} type="number" min="0.00000001" step="any" value={manualRate} onChange={e=>{setManualRate(e.target.value);setFxPreview(null)}}/>}<div className="row wrap"><button onClick={previewCurrency} disabled={busy}>{t('Preview rate')}</button>{fxPreview&&<strong>1 {data.currency} = {fxPreview.rate} {targetCurrency} · {fxPreview.manual?t('Manual rate'):`${fxPreview.provider.toUpperCase()} ${fxPreview.date||''}`}</strong>}</div>{fxError&&<Message error={fxError}/>}<div className="row wrap"><button className="primary" disabled={busy} onClick={saveCurrency}>{t('Save currency setup')}</button><button onClick={()=>setFxOpen(false)}>{t('Cancel')}</button></div></section></div>}
</div></section></div>}</div></>;
}
