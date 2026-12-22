import React, { useEffect, useState } from 'react';
import { ArrowDown, ArrowUp, ArrowUpDown, Download, Plus, Search, SlidersHorizontal, X } from 'lucide-react';
import { AdminPager, StatusChip } from './AdminDashboard';
import { Empty, Message, Spinner } from './common';
import { coordinate } from './AdminReceiptLocation';
import { t } from './i18n';

const DISPLAY_FIELDS = {
  users: ['id', 'name', 'username', 'email', 'status', 'created_at'],
  cases: ['id', 'user_id', 'module', 'status', 'created_at'],
  split_bill_sessions: ['id', 'case_id', 'status', 'expected_participants_count', 'created_at'],
  pruvs_expense_reports: ['id', 'name', 'user_id', 'currency', 'created_at'],
  pruvs_push_events: ['id', 'user_id', 'title', 'status', 'created_at'],
};
const OPERATORS = { eq: 'Is exactly', contains: 'Contains', gte: 'On or after / at least', lte: 'On or before / at most', empty: 'Is empty' };
const defaultCondition = { field: '', operator: 'eq', value: '' };
const titleKeys = {
  id: 'ID', user_id: 'User ID', created_at: 'Created', updated_at: 'Updated', name: 'Name',
  status: 'Status', email: 'Email', currency: 'Currency', username: 'Username', case_id: 'Receipt ID',
};
const fieldName = key => t(titleKeys[key] || key.replaceAll('_', ' ').replace(/^./, c => c.toUpperCase()));
const dateField = field => /DATE|TIME/i.test(field?.type || '');
const numericField = field => /INT|FLOAT|DECIMAL|NUMERIC|REAL/i.test(field?.type || '');
const boolField = field => /BOOL/i.test(field?.type || '');
const textField = field => /CHAR|TEXT|STRING/i.test(field?.type || '');

function cell(row, key, field) {
  const value = row[key];
  if(key==='latitude'||key==='longitude')return coordinate(value);
  if (value === null || value === undefined || value === '') return '—';
  if (key === 'status') return <StatusChip value={value}/>;
  if (typeof value === 'boolean') return t(value ? 'Yes' : 'No');
  if (dateField(field) && typeof value === 'string') {
    const date = new Date(value);
    if (!Number.isNaN(date.valueOf())) {
      return new Intl.DateTimeFormat(document.documentElement.lang === 'ro' ? 'ro-RO' : 'en-GB',
        { dateStyle: 'medium' }).format(date);
    }
  }
  return typeof value === 'object' ? JSON.stringify(value) : String(value);
}

export default function AdminRecordList({
  entity, info, records, q, conditions, legacyFilter, showDeleted, sort, direction, limit, offset,
  onApply, onClear, onDeleted, onSort, onLimit, onPage, onOpen, onExport, busy,
}) {
  const [search, setSearch] = useState(q);
  const [draft, setDraft] = useState(conditions);
  const [advanced, setAdvanced] = useState(Boolean(conditions.length));
  const [allColumns, setAllColumns] = useState(false);
  useEffect(() => { setSearch(q); setDraft(conditions); }, [q, conditions]);
  const fields = info?.fields || [];
  const byName = Object.fromEntries(fields.map(field => [field.name, field]));
  const keys = allColumns ? fields.map(field => field.name)
    : (DISPLAY_FIELDS[entity] || fields.slice(0, 7).map(field => field.name)).filter(key => byName[key]);
  const baseKeys = keys.length ? keys : fields.slice(0, 7).map(field => field.name);
  const displayed = entity==='cases' ? [...baseKeys,'latitude','longitude'] : baseKeys;
  const activeFilters = conditions.length + Number(Boolean(legacyFilter.field)) + Number(Boolean(q));
  const update = (index, changes) => setDraft(current => current.map((item, i) => i === index ? { ...item, ...changes } : item));
  const apply = event => {
    event.preventDefault();
    onApply(search.trim(), draft.filter(item => item.field && (item.operator === 'empty' || item.value.trim())));
  };
  return <section className="core-admin-card core-admin-records">
    <div className="core-admin-card-heading"><div><h2>{info?.label ? t(info.label) : t('Records')}</h2>
      <span className="core-admin-muted" aria-live="polite">{records.data ? records.data.total.toLocaleString() + ' ' + t('matching records') : '—'}</span></div>
      <button type="button" className="secondary" disabled={busy || records.loading || !info} onClick={onExport}><Download size={16}/> {t('Export CSV')}</button></div>
    <form className="core-admin-filter-form" onSubmit={apply}>
      <div className="core-admin-search-row">
        <label className="core-admin-search"><Search size={17}/><input aria-label={t('Search records')} placeholder={t('Search these records…')}
          value={search} onChange={event => setSearch(event.target.value)} maxLength={240}/></label>
        <button type="button" className="secondary" aria-expanded={advanced} onClick={() => setAdvanced(value => !value)}>
          <SlidersHorizontal size={16}/> {t('Filters')}{activeFilters ? ' (' + activeFilters + ')' : ''}</button>
        <button type="submit" className="primary">{t('Apply')}</button>
      </div>
      {advanced && <div className="core-admin-filter-box">
        {draft.map((condition, index) => {
          const field = byName[condition.field];
          const operators = ['eq', ...(textField(field) ? ['contains'] : []),
            ...(numericField(field) || dateField(field) ? ['gte', 'lte'] : []), ...(field?.nullable ? ['empty'] : [])];
          return <div className="core-admin-filter-row" key={index}>
            <label>{t('Field')}<select value={condition.field} onChange={event => update(index, {
              field: event.target.value, operator: 'eq', value: '',
            })}><option value="">{t('Choose a field')}</option>
              {fields.map(item => <option value={item.name} key={item.name}>{fieldName(item.name)}</option>)}</select></label>
            <label>{t('Condition')}<select disabled={!field} value={condition.operator} onChange={event => update(index, { operator: event.target.value })}>
              {operators.map(operator => <option value={operator} key={operator}>{t(OPERATORS[operator])}</option>)}</select></label>
            {condition.operator !== 'empty' && <label>{t('Value')}{boolField(field)
              ? <select value={condition.value} onChange={event => update(index, { value: event.target.value })}>
                <option value="">—</option><option value="true">{t('Yes')}</option><option value="false">{t('No')}</option>
              </select>
              : <input disabled={!field} value={condition.value} onChange={event => update(index, { value: event.target.value })}
                type={dateField(field) ? 'date' : numericField(field) ? 'number' : 'text'} step={numericField(field) ? 'any' : undefined} maxLength={500}/>}</label>}
            <button type="button" className="core-admin-icon-btn" aria-label={t('Remove filter')} onClick={() => setDraft(items => items.filter((_, i) => i !== index))}><X size={16}/></button>
          </div>;
        })}
        <button type="button" className="secondary" disabled={draft.length >= 5} onClick={() => setDraft(items => [...items, { ...defaultCondition }])}><Plus size={16}/> {t('Add condition')}</button>
      </div>}
      {activeFilters > 0 && <div className="core-admin-filter-tags">
        {q && <span>{t('Search')}: {q}</span>}
        {legacyFilter.field && <span>{fieldName(legacyFilter.field)} = {legacyFilter.value}</span>}
        {conditions.map((condition, i) => <span key={i}>{fieldName(condition.field)} · {t(OPERATORS[condition.operator])} {condition.value}</span>)}
        <button type="button" className="core-admin-link" onClick={() => { setSearch(''); setDraft([]); onClear(); }}>{t('Clear filters')}</button>
      </div>}
    </form>
    <div className="core-admin-table-tools">
      {entity === 'users' && <label className="check"><input type="checkbox" checked={showDeleted} onChange={event => onDeleted(event.target.checked)}/>{t('Show removed accounts')}</label>}
      <label className="check"><input type="checkbox" checked={allColumns} onChange={event => setAllColumns(event.target.checked)}/>{t('Show all columns')}</label>
      <label>{t('Rows per page')} <select value={limit} onChange={event => onLimit(Number(event.target.value))}>
        {[25, 50, 100].map(size => <option key={size}>{size}</option>)}</select></label>
    </div>
    {records.loading ? <Spinner/> : records.error ? <Message error={records.error}/> :
      !records.data?.rows.length ? <Empty>{t('No records found.')}</Empty> :
        <div className="core-admin-table-scroll"><table className="core-admin-table">
          <thead><tr>{displayed.map(key => {
            if(entity==='cases'&&(key==='latitude'||key==='longitude'))return <th key={key} scope="col">{fieldName(key)}</th>;
            const Icon = sort === key ? direction === 'asc' ? ArrowUp : ArrowDown : ArrowUpDown;
            return <th scope="col" key={key} aria-sort={sort === key ? direction === 'asc' ? 'ascending' : 'descending' : 'none'}>
              <button type="button" onClick={() => onSort(key)}>{fieldName(key)} <Icon size={13}/></button></th>;
          })}{info?.pk && <th scope="col">{t('Actions')}</th>}</tr></thead>
          <tbody>{records.data.rows.map((row, i) => <tr key={row[info?.pk] ?? i}>
            {displayed.map(key => <td key={key} title={row[key] == null ? undefined : String(row[key])}>{cell(row, key, byName[key])}</td>)}
            {info?.pk && <td><button className="core-admin-table-link" type="button" disabled={busy} onClick={() => onOpen(row)}>{t('Open record')}</button></td>}
          </tr>)}</tbody>
        </table></div>}
    <AdminPager offset={offset} limit={limit} total={records.data?.total || 0} setOffset={onPage} loading={records.loading}/>
  </section>;
}
