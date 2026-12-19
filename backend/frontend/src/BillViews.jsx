import React from 'react';
import {NavLink} from 'react-router-dom';
import {t} from './i18n';

export default function BillViews(){
  return <nav className="bill-views" aria-label={t('Bills')}>
    <NavLink to="/bills">{t('Split bills')}</NavLink>
    <NavLink to="/history">{t('Receipts')}</NavLink>
  </nav>;
}
