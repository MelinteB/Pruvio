import React from 'react';
import {Link} from 'react-router-dom';
import {ArrowUpRight,Users,ReceiptText,RefreshCcw} from 'lucide-react';
import {t} from '../i18n';
import {money} from '../api';
import {Spinner,Message} from '../common';

export default function HomeActivity({data,error,loading,onRetry,formatDate,children}){
  const rows=value=>Array.isArray(value)?value.filter(row=>row&&typeof row==='object'):[];
  const active=rows(data?.bills).filter(b=>b.status==='open'&&b.token).slice(0,3);
  const receipts=rows(data?.receipts).slice(0,3);
  return <section id="home-activity" tabIndex={-1} className="activity home-activity" aria-label={t('Recent activity')} aria-busy={loading}>
    {error&&<><Message error={error}/><button type="button" className="secondary home-activity-retry" onClick={onRetry}><RefreshCcw size={16}/>{t('Retry')}</button></>}
    {loading&&!data&&<Spinner/>}
    {(!loading||data)&&<>
      <section className="home-activity-group" aria-labelledby="home-open-bills"><div className="home-activity-heading"><h2 id="home-open-bills">{t('Open bills')}</h2><Link className="home-activity-all" to="/bills">{t('View all')}<ArrowUpRight size={14}/></Link></div>
        {active.map(b=><Link className="home-activity-row" key={b.token} to={'/bill/'+encodeURIComponent(b.token)}><Users/><span>{b.source_name||t('Shared bill')}<small>{t('Your share')}</small></span><strong>{money(b.my_total,b.currency)}</strong><ArrowUpRight size={17}/></Link>)}
        {!active.length&&!error&&<p className="home-activity-empty">{t('No open splits.')}</p>}
      </section>
      <section className="home-activity-group" aria-labelledby="home-recent-receipts"><div className="home-activity-heading"><h2 id="home-recent-receipts">{t('Recent receipts')}</h2><Link className="home-activity-all" to="/history">{t('View all')}<ArrowUpRight size={14}/></Link></div>
        {receipts.map(r=><Link className="home-activity-row" key={r.case_id} to={'/receipt/'+encodeURIComponent(r.case_id)}><ReceiptText/><span>{r.merchant_name||t('Receipt')}<small>{formatDate(r.scan_date||r.created_at)}</small></span><strong>{money(r.receipt_total,r.currency)}</strong><ArrowUpRight size={17}/></Link>)}
        {!receipts.length&&!error&&<p className="home-activity-empty">{t('No receipts in this view.')}</p>}
      </section>
      {children}
    </>}
  </section>;
}
