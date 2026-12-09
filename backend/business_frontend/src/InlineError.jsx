import React,{useEffect,useState} from 'react';
import {AlertCircle,X} from 'lucide-react';
import {useBusinessLanguage} from './i18n.jsx';

export function userMessage(value){
  const text=String(value||'').trim();
  const lower=text.toLowerCase();
  if(!text)return 'We could not complete this action. Please try again.';
  if(lower.includes('only public https websites and images are supported'))
    return 'This picture link cannot be used. Choose a public HTTPS image or upload the picture directly.';
  if(/failed to fetch|networkerror|load failed|network request failed/.test(lower))
    return 'We could not connect right now. Check your internet connection and try again.';
  if(/^(operation failed|request failed)\s*\(409\)$/.test(lower))
    return 'This item changed and cannot be saved right now. Refresh the page and try again.';
  if(/^(operation failed|request failed)\s*\(403\)$/.test(lower))
    return 'Your account does not have permission to complete this action.';
  if(/^(operation failed|request failed)\s*\(422\)$/.test(lower))
    return 'Some of the information is missing or invalid. Review the fields and try again.';
  if(/^request failed(?:\s*\(\d+\))?$|^operation failed(?:\s*\(\d+\))?$|^api failed$/.test(lower))
    return 'We could not complete that action. Check the information and try again. If it continues, contact support.';
  if(/internal server error|\bhttp 5\d\d\b/.test(lower))
    return 'Something went wrong on our side. Please try again in a moment. If it continues, contact support.';
  return text;
}

const InlineError=React.forwardRef(function InlineError({message,children,onDismiss,className=''},ref){
  const {t}=useBusinessLanguage();
  const [dismissed,setDismissed]=useState(false);
  const text=userMessage(message??children);
  useEffect(()=>setDismissed(false),[text]);
  if(dismissed)return null;
  return <div ref={ref} className={['pruvs-inline-error',className].filter(Boolean).join(' ')} role="alert" aria-live="assertive">
    <AlertCircle size={16} aria-hidden="true"/>
    <span>{t(text)}</span>
    <button type="button" className="pruvs-inline-error-dismiss" aria-label={t('Dismiss error')} title={t('Dismiss error')} onClick={()=>{setDismissed(true);onDismiss?.()}}><X size={15}/></button>
  </div>;
});
export default InlineError;
