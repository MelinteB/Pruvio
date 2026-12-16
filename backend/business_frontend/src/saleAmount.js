// Convert the decimal input to minor units without rounding extra digits.
export function readMinor(raw) {
  const match=/^(\d+)(?:\.(\d{1,2}))?$/.exec(raw.trim());
  if(!match)return null;
  const amount=Number(match[1])*100+Number((match[2]||'').padEnd(2,'0'));
  return Number.isSafeInteger(amount)&&amount>0&&amount<=10_000_000?amount:null;
}
