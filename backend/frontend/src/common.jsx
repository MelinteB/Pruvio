import {ScreenMark, Placeholder} from "./Motion";
import { t } from "./i18n";
import React, { createContext, useContext, useState, useEffect, useId } from 'react';
import { LoaderCircle, AlertCircle, CheckCircle2, X } from 'lucide-react';
export const Context = createContext(null);
export const useApp = () => useContext(Context);
export function useLoad(loader, deps = []) {
  const [data, setData] = useState(null),
    [error, setError] = useState(''),
    [loading, setLoading] = useState(true);
  async function reload() {
    setError('');
    try {
      setData(await loader());
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }
  useEffect(() => {
    let active = true;
    setLoading(true);
    setError('');
    loader().then(d => active && setData(d)).catch(e => active && setError(e.message)).finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, deps);
  return {
    data,
    setData,
    error,
    loading,
    reload
  };
}
function userFriendlyError(value){
  const text=String(value||'').trim();
  const lower=text.toLowerCase();
  if(/failed to fetch|network error|network request failed|load failed/.test(lower))
    return t("We couldn't connect to Pruvs right now. Check your internet connection and try again.");
  if(/^(request|operation) failed(?:\\s*\\(\\d{3}\\))?$|^api failed$/.test(lower))
    return t("We couldn't complete this request right now. Try again in a moment. If it continues, contact support.");
  if(/unexpected token.*json|not valid json|traceback (most recent call last)|sqlalchemy\.|service unavailable|internal server error|\\bhttp 5\\d\\d\\b/.test(lower))
    return t("Something went wrong on our side. Please try again in a moment. If it continues, contact support.");
  return text;
}
export function Message({
  error,
  children
}) {
  const [dismissed,setDismissed]=useState(false);
  useEffect(()=>{setDismissed(false)},[error]);
  if(error&&dismissed)return null;
  return <div role={error ? 'alert' : 'status'} aria-live={error?'assertive':'polite'} className={'message ' + (error ? 'error message-viewport' : 'success')}>
    {error ? <AlertCircle size={18} /> : <CheckCircle2 size={18} />}<span>{children || (error?userFriendlyError(error):'')}</span>
    {error&&<button type="button" className="message-dismiss" aria-label={t("Dismiss error")} onClick={()=>setDismissed(true)}><X size={17}/></button>}
  </div>;
}
export function Spinner() {
  return <div className="loading" role="status"><Placeholder/> {t("Loading…")}</div>;
}
export function Field({
  label,
  children,
  ...props
}) {
  const generated = useId(),
    id = props.id || generated;
  return <div className="field"><label htmlFor={id}>{label}</label>{children ? React.cloneElement(children, {
      id
    }) : <input {...props} id={id} />}</div>;
}
export function Check({
  label,
  ...props
}) {
  return <label className="check"><input type="checkbox" {...props} /><span>{label}</span></label>;
}
export function Badge({
  children
}) {
  return <span className={'badge ' + (children === 'open' ? 'blue' : children === 'settled' || children === 'active' ? 'green' : '')}>{children}</span>;
}
export function Title({
  kind, eyebrow,
  title,
  children,
  action
}) {
  return <div className="page-title"><div><div className="eyebrow">{eyebrow}</div><div className="motion-heading"><ScreenMark kind={kind}/><h1>{title}</h1></div>{children && <p>{children}</p>}</div>{action}</div>;
}
export function Panel({
  title,
  children,
  className = ''
}) {
  return <section className={'panel ' + className}>{title && <h2>{title}</h2>}{children}</section>;
}
export function Action({
  onClick,
  children,
  className = '',
  ...props
}) {
  const [busy, setBusy] = useState(false);
  return <button {...props} aria-busy={busy} disabled={props.disabled || busy} className={className} onClick={async e => {
    if (busy) return;
    setBusy(true);
    try {
      await onClick?.(e);
    } finally {
      setBusy(false);
    }
  }}>{busy ? <LoaderCircle size={17} className="spin" /> : null}{children}</button>;
}
export function Empty({
  children
}) {
  return <div className="empty"><ScreenMark/>{children}</div>;
}
