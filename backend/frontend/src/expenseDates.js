export function billPeriod(details,customPeriod){
  return customPeriod??[details.departure_date||'',details.return_date||''];
}

export function previewAmounts(items,sources){
  return Object.entries(items).map(([key,item])=>({
    currency:sources.get(key)?.currency,
    claimed_amount:item.claimed_amount,
    expense_date:item.expense_date,
  }));
}
