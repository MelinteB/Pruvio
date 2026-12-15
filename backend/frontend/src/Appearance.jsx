import React,{useEffect,useState} from 'react';
import {Moon,Sun} from 'lucide-react';
import {t} from './i18n';

const key='pruvs-core-appearance';
export function applyAppearance(value){
  const theme=value==='dark'?'dark':'light';
  document.documentElement.dataset.appearance=theme;
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content',theme==='dark'?'#091225':'#f5f7fc');
  return theme;
}
export function initialAppearance(){
  try{
    const saved=localStorage.getItem(key);
    if(saved==='light'||saved==='dark')return saved;
  }catch{}
  return window.matchMedia?.('(prefers-color-scheme: dark)')?.matches?'dark':'light';
}
export function useAppearance(){
  useEffect(()=>{
    function sync(event){if(event.key===key)applyAppearance(initialAppearance())}
    window.addEventListener('storage',sync);
    return ()=>window.removeEventListener('storage',sync);
  },[]);
}
export function Appearance({compact=false}){
  const [theme,setTheme]=useState(()=>document.documentElement.dataset.appearance||initialAppearance());
  const [temporary,setTemporary]=useState(false);
  useEffect(()=>{
    const sync=()=>setTheme(document.documentElement.dataset.appearance);
    const observer=new MutationObserver(sync);
    observer.observe(document.documentElement,{attributes:true,attributeFilter:['data-appearance']});
    return ()=>observer.disconnect();
  },[]);
  function choose(value){
    const next=applyAppearance(value);
    setTheme(next);
    try{localStorage.setItem(key,next);setTemporary(false)}catch{setTemporary(true)}
  }
  if(compact)return <button type="button" className="theme-shortcut" role="switch" aria-label={t('Dark mode')} title={t('Appearance')} aria-checked={theme==='dark'} onClick={()=>choose(theme==='dark'?'light':'dark')}>
    {theme==='dark'?<Sun size={19}/>:<Moon size={19}/>}
  </button>
  return <section className="appearance-row">
    <strong>{t('Appearance')}</strong>
    <div className="appearance-toggle" role="group" aria-label={t('Appearance')}>
      {[[Sun,'light','Light'],[Moon,'dark','Dark']].map(([Icon,value,label])=>
        <button key={value} type="button" aria-pressed={theme===value} onClick={()=>choose(value)}><Icon size={16}/>{t(label)}</button>)}
    </div>
    {temporary&&<small role="status">{t('This preference is temporary because device storage is unavailable.')}</small>}
  </section>
}
