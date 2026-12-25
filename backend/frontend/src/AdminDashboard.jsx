import ServiceWindow from './ServiceWindow';
import SubscriptionCheck from './SubscriptionCheck';
import React, { useState } from 'react';
import { Activity, ArrowRight, Bell, CalendarClock, CreditCard, FileBarChart, ReceiptText, RefreshCw, Users } from 'lucide-react';
import { request } from './api';
import { Empty, Message, Spinner, useLoad } from './common';
import { getLanguage, t } from './i18n';

export const CORE_DATASETS = [
  ['users', 'Users', Users],
  ['cases', 'Receipts', ReceiptText],
  ['split_bill_sessions', 'Split bills', Activity],
  ['pruvs_expense_reports', 'Expense reports', FileBarChart],
  ['pruvs_push_events', 'Notifications', Bell],
];

const locale = () => document.documentElement.lang === 'ro' ? 'ro-RO' : 'en-GB';
const number = value => new Intl.NumberFormat(locale()).format(value ?? 0);
const shortDate = value => new Intl.DateTimeFormat(locale(), { day: 'numeric', month: 'short', timeZone: 'UTC' }).format(new Date(value));
const planLabel = value => ({ plus: 'Plus', business: 'Pro', free: 'Free' })[value] || '—';
function stateLabel(value) {
  if (!value) return t('Unknown status');
  const label = t(value);
  return label === value ? t(value.replaceAll('_', ' ')) : label;
}
const invoiceAmount = (value, currency) => new Intl.NumberFormat(locale(), {
  style: 'currency', currency: currency.toUpperCase(),
}).format(value / 100);
const dateTime = value => {
  if (!value) return '—';
  const date = new Date(/Z$|[+-]\d\d:\d\d$/.test(value) ? value : value + 'Z');
  return new Intl.DateTimeFormat(locale(), { dateStyle: 'medium', timeStyle: 'short' }).format(date);
};

export function StatusChip({ value }) {
  const tone = ['active', 'paid', 'completed', 'settled', 'sent', 'approved'].includes(value) ? 'positive'
    : ['blocked', 'deleted', 'canceled', 'unpaid', 'failed', 'processing_failed'].includes(value) ? 'negative'
    : ['past_due', 'pending', 'processing', 'incomplete', 'trialing', 'paused'].includes(value) ? 'attention' : 'neutral';
  return <span className={'core-admin-status ' + tone}>{stateLabel(value)}</span>;
}

function DateWindow({ days, setDays }) {
  return <div className="core-admin-window" role="group" aria-label={t('Reporting period')}>
    {[7, 30, 90].map(day => <button key={day} type="button" aria-pressed={day === days}
      onClick={() => setDays(day)}>{day} {t('days')}</button>)}
  </div>;
}

function DailyChart({ title, dates, values, tone = 'teal' }) {
  if (!dates?.length) return <Empty>{t('No activity in this period.')}</Empty>;
  const peak = Math.max(1, ...values);
  const sum = values.reduce((total, item) => total + item, 0);
  const ticks = [...new Set([0, Math.round((dates.length - 1) / 2), dates.length - 1])];
  return <figure className={'core-admin-chart ' + tone}>
    <figcaption className="core-admin-chart-caption">
      <strong>{number(sum)}</strong><span>{title}</span>
    </figcaption>
    <div className="core-admin-plot" role="img" aria-label={title + ', ' + number(sum)}>
      <div className="core-admin-scale" aria-hidden="true"><span>{number(peak)}</span><span>0</span></div>
      <div className="core-admin-columns" aria-hidden="true">
        {dates.map((day, i) => <div key={day} className="core-admin-bar-cell" title={shortDate(day) + ' · ' + number(values[i])}>
          <div className="core-admin-bar" style={{ height: values[i] ? (100 * values[i] / peak) + '%' : '1px' }} />
        </div>)}
      </div>
    </div>
    <div className="core-admin-chart-dates" aria-hidden="true">{ticks.map(i => <span key={dates[i]}>{shortDate(dates[i])}</span>)}</div>
    <details className="core-admin-chart-data"><summary>{t('Daily values')}</summary>
      <ul>{dates.map((day, i) => <li key={day}><span>{shortDate(day)}</span><strong>{number(values[i])}</strong></li>)}</ul>
    </details>
  </figure>;
}

function Distribution({ rows, onChoose }) {
  if (!rows.length) return <Empty>{t('No status breakdown available.')}</Empty>;
  const maximum = Math.max(1, ...rows.map(row => row.count));
  return <div className="core-admin-distribution">{rows.map(row => {
    const content = <><span className="core-admin-distribution-label">{row.label}</span>
      <strong>{number(row.count)}</strong><span className="core-admin-meter" aria-hidden="true">
        <span style={{ width: (100 * row.count / maximum) + '%' }} /></span></>;
    return onChoose && row.key ? <button type="button" key={row.key} onClick={() => onChoose(row.key)}>{content}</button>
      : <div className="core-admin-distribution-item" key={row.key}>{content}</div>;
  })}</div>;
}

export function OperationsOverview({ openRecords }) {
  const [days, setDays] = useState(30);
  const [metric, setMetric] = useState('users');
  const overview = useLoad(() => request('/admin/management-overview?days=' + days), [days]);
  const dataset = overview.data?.datasets?.[metric];
  const metricLabel = t(CORE_DATASETS.find(item => item[0] === metric)[1]);
  return <section aria-label={t('Operations overview')}>
    <div className="core-admin-section-head"><div><h2>{t('Platform activity')}</h2><p>{t('Review new records by date and drill into current statuses.')}</p></div>
      <DateWindow days={days} setDays={setDays}/></div>
    {overview.error && <Message error={overview.error} />}
    <ServiceWindow/>
    <div className="core-admin-metrics">
      {CORE_DATASETS.map(([key, label, Icon]) => <button type="button" key={key} aria-pressed={key === metric}
        className="core-admin-kpi" onClick={() => setMetric(key)}>
        <span className="core-admin-icon"><Icon size={17} /></span><span>{t(label)}</span>
        <strong>{overview.data ? number(overview.data.datasets[key]?.total) : '—'}</strong>
      </button>)}
    </div>
    {overview.loading ? <Spinner/> : dataset && <div className="core-admin-charts">
      <section className="core-admin-card"><h3>{t('New records over time')}</h3>
        <DailyChart title={metricLabel} dates={overview.data.dates} values={dataset.daily}/></section>
      <section className="core-admin-card"><h3>{t('Current status')}</h3>
        <Distribution rows={dataset.statuses.map(row => ({ key: row.status, label: <StatusChip value={row.status}/>, count: row.count }))}
          onChoose={status => openRecords(metric, status)}/>
        <button type="button" className="core-admin-link" onClick={() => openRecords(metric)}>{t('View records')} <ArrowRight size={15}/></button>
      </section>
    </div>}
  </section>;
}

const FOCUS = [
  ['active', 'Paid periods active', CreditCard],
  ['renewing', 'Renew in 7 days', CalendarClock],
  ['ending', 'Cancel at period end', CalendarClock],
  ['attention', 'Payment attention', Activity],
];

export function SubscriptionOverview({ openUser }) {
  const ro=getLanguage()==='ro';
  const differenceLabels=ro
    ? {access:'Lipsește accesul plătit',plan:'Plan diferit',expiry:'Data expirării diferă'}
    : {access:'Paid access missing',plan:'Plan mismatch',expiry:'Expiry date mismatch'};
  const issueLabel=ro?'Diferențe de acces':'Access discrepancies';
  const [days, setDays] = useState(30);
  const [filters, setFilters] = useState({ q: '', plan: '', status: '', focus: '', offset: 0 });
  const [search, setSearch] = useState('');
  const [acquisitionOffset, setAcquisitionOffset] = useState(0);
  const query = new URLSearchParams({ days, ...filters }).toString();
  const accounts = useLoad(() => request('/commerce/billing/admin/subscriptions?' + query), [query]);
  const acquisitions = useLoad(() => request('/commerce/billing/admin/subscription-acquisitions?days=' + days), [days]);
  const update = changes => setFilters(previous => ({ ...previous, offset: 0, ...changes }));
  const counts = {};
  const plans = {};
  const acquisitionDays = {};
  const paidByCurrency = {};
  const acquired = (acquisitions.data?.rows || []).slice().sort((a, b) => b.paid_day.localeCompare(a.paid_day));
  const summary = accounts.data?.summary;
  for (const row of accounts.data?.distribution || []) {
    counts[row.status] = (counts[row.status] || 0) + row.count;
    if (row.plan) plans[row.plan] = (plans[row.plan] || 0) + row.count;
  }
  for (const row of acquired) {
    acquisitionDays[row.paid_day] = (acquisitionDays[row.paid_day] || 0) + 1;
    if (row.currency) paidByCurrency[row.currency] = (paidByCurrency[row.currency] || 0) + row.amount_minor;
  }
  return <section aria-label={t('Subscription management')}>
    <div className="core-admin-section-head"><div><h2>{t('Subscription management')}</h2>
      <p>{t('Track initial payments, renewals and subscriptions that need attention.')}</p></div>
      <DateWindow days={days} setDays={value => { setDays(value); setAcquisitionOffset(0); }}/></div>
    {accounts.error && <Message error={accounts.error}/>}
    <div className="core-admin-metrics core-admin-sub-metrics">
      {FOCUS.map(([key, label, Icon]) => <button key={key} type="button" className="core-admin-kpi" aria-pressed={filters.focus === key}
        onClick={() => update({ focus: filters.focus === key ? '' : key })}>
        <span className="core-admin-icon"><Icon size={17}/></span><span>{t(label)}</span>
        <strong>{summary ? number(summary[key]) : '—'}</strong>
      </button>)}
    </div>
    <div className="core-admin-charts">
      <section className="core-admin-card">
        <div className="core-admin-card-heading"><div><h3>{t('Paid subscription acquisition')}</h3><span className="core-admin-muted">{t("Stripe")}</span></div>
          <button type="button" className="core-admin-icon-btn" onClick={acquisitions.reload} disabled={acquisitions.loading} aria-label={t('Refresh acquisition history')}><RefreshCw size={16}/></button></div>
        {acquisitions.loading ? <Spinner/> : acquisitions.error ? <Message error={acquisitions.error}/> : <DailyChart tone="blue"
          title={t('Paid initial invoices')} dates={acquisitions.data?.dates}
          values={(acquisitions.data?.dates || []).map(day => acquisitionDays[day] || 0)}/>}
        <div className="core-admin-inline-stats">
          <div><strong>{summary ? number(summary.checkouts) : '—'}</strong><span>{t('Checkout attempts')}</span></div>
          {Object.entries(paidByCurrency).map(([currency, value]) => <div key={currency}>
            <strong>{invoiceAmount(value, currency)}</strong>
            <span>{t('Initial invoice amounts paid')}</span></div>)}
        </div>
        <p className="core-admin-muted">{t('Counts paid initial invoices created in this period and matched to a current Core subscription ID. Renewals and admin-assigned plans are excluded.')}</p>
        {acquisitions.data?.truncated && <p role="status">{t('Stripe returned more invoices than this view can scan. Choose a shorter period for complete counts.')}</p>}
      </section>
      <section className="core-admin-card"><h3>{t('Current Stripe status')}</h3>
        <Distribution rows={Object.entries(counts).map(([key, count]) => ({ key, count, label: <StatusChip value={key}/> }))}
          onChoose={status => update({ status })}/>
        <h3 className="core-admin-subtitle">{t('Plan mix')}</h3>
        <Distribution rows={Object.entries(plans).map(([key, count]) => ({ key, count, label: planLabel(key) }))}
          onChoose={plan => update({ plan })}/>
      </section>
    </div>
    {acquired.length > 0 && <details className="core-admin-card core-admin-acquired-records">
      <summary>{t('Acquisition records')} <strong>{number(acquired.length)}</strong></summary>
      <div className="core-admin-table-scroll"><table className="core-admin-table">
        <thead><tr>{['Paid date', 'Customer', 'Initial plan', 'Amount paid'].map(column => <th scope="col" key={column}>{t(column)}</th>)}</tr></thead>
        <tbody>{acquired.slice(acquisitionOffset, acquisitionOffset + 10).map((row, i) => <tr key={acquisitionOffset + i}>
          <td>{shortDate(row.paid_day)}</td><td><button className="core-admin-table-link" type="button" onClick={() => openUser(row.user_id)}>#{row.user_id}</button></td>
          <td>{planLabel(row.plan)}</td><td>{row.currency ? invoiceAmount(row.amount_minor, row.currency) : '—'}</td>
        </tr>)}</tbody>
      </table></div>
      <AdminPager offset={acquisitionOffset} limit={10} total={acquired.length} setOffset={setAcquisitionOffset} loading={acquisitions.loading}/>
    </details>}
    <section className="core-admin-card core-admin-records">
      <div className="core-admin-card-heading"><div><h3>{t('Subscription records')}</h3><span className="core-admin-muted">
        {accounts.data ? number(accounts.data.total) + ' ' + t('matching records') : '—'}</span></div>
        <button className="core-admin-icon-btn" type="button" onClick={accounts.reload} disabled={accounts.loading} aria-label={t('Refresh records')}><RefreshCw size={16}/></button>
      </div>
      <div className="row wrap">
        <button type="button" className={filters.focus==='discrepancies'?'primary':'secondary'}
          disabled={accounts.loading} aria-pressed={filters.focus==='discrepancies'}
          onClick={()=>update({focus:filters.focus==='discrepancies'?'':'discrepancies'})}>
          {issueLabel} · {summary?number(summary.discrepancies):'—'}
        </button>
        <small className="core-admin-muted">{ro
          ? 'Total pentru toate abonamentele active plătite. Comparăm datele salvate în Pruvs. Verifică fiecare caz în Stripe.'
          : 'Total across active paid subscriptions. Based on saved Pruvs records. Check each flagged account against Stripe.'}</small>
      </div>
      <form className="core-admin-sub-filters" onSubmit={event => { event.preventDefault(); update({ q: search.trim() }); }}>
        <label>{t('Search')}<input value={search} onChange={event => setSearch(event.target.value)} placeholder={t('Name, email or user ID')} maxLength={120}/></label>
        <label>{t('Plan')}<select value={filters.plan} onChange={event => update({ plan: event.target.value })}>
          <option value="">{t('All plans')}</option><option value="plus">{t("Plus")}</option><option value="business">{t("Pro")}</option></select></label>
        <label>{t('Status')}<select value={filters.status} onChange={event => update({ status: event.target.value })}>
          <option value="">{t('All statuses')}</option>{Object.keys(counts).map(status => <option key={status} value={status}>{stateLabel(status)}</option>)}</select></label>
        <label>{t('Renewal and payment')}<select value={filters.focus} onChange={event => update({ focus: event.target.value })}>
          <option value="">{t('All subscription records')}</option><option value="discrepancies">{issueLabel}</option>{FOCUS.map(([key, label]) => <option key={key} value={key}>{t(label)}</option>)}</select></label>
        <button className="primary" type="submit">{t('Search')}</button>
      </form>
      {accounts.loading ? <Spinner/> : accounts.error ? null : !accounts.data?.rows.length ? <Empty>{t('No records found.')}</Empty>
        : <div className="core-admin-table-scroll"><table className="core-admin-table">
          <thead><tr>{['Customer', 'Plan', 'Status', 'Last payment verified', 'Period ends', 'Renewal', 'Stripe'].map(column => <th key={column} scope="col">{t(column)}</th>)}</tr></thead>
          <tbody>{accounts.data.rows.map(row => <tr key={row.user_id}><td>
            <button type="button" className="core-admin-table-link" onClick={() => openUser(row.user_id)}>{row.name || row.email || '#' + row.user_id}</button>
            {row.name && row.email && <small>{row.email}</small>}</td><td>{planLabel(row.plan)}</td><td><StatusChip value={row.status}/>
              {row.local_differences?.map(code=><small key={code}>{differenceLabels[code]}</small>)}</td>
            <td>{dateTime(row.last_payment_verified)}</td><td>{dateTime(row.period_end)}</td>
            <td>{row.period_end && !['canceled', 'incomplete_expired'].includes(row.status) ?
              t(row.cancel_at_period_end ? 'Ends this period' : 'No cancellation scheduled') : '—'}</td><td><SubscriptionCheck userId={row.user_id}/></td></tr>)}</tbody>
        </table></div>}
      <AdminPager offset={filters.offset} limit={25} total={accounts.data?.total || 0}
        setOffset={offset => update({ offset })} loading={accounts.loading}/>
    </section>
  </section>;
}

export function AdminPager({ offset, limit, total, setOffset, loading }) {
  return <div className="core-admin-pager">
    <span aria-live="polite">{total ? number(offset + 1) + '–' + number(Math.min(offset + limit, total)) : '0'} {t('of')} {number(total)}</span>
    <div><button type="button" disabled={loading || offset === 0} onClick={() => setOffset(Math.max(0, offset - limit))}>{t('Previous')}</button>
      <button type="button" disabled={loading || offset + limit >= total} onClick={() => setOffset(offset + limit)}>{t('Next')}</button></div>
  </div>;
}
