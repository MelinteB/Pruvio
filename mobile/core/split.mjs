export function splitAmount(amount, count) {
  const match = /^(\d{1,8})(?:[.,](\d{1,2}))?$/.exec(amount.trim());
  if (!match || !/^[1-9]\d?$/.test(count)) return null;
  const cents = Number(match[1]) * 100 + Number((match[2] || '').padEnd(2, '0'));
  if (!cents) return null;
  const people = Number(count);
  const base = Math.floor(cents / people);
  const extra = cents % people;
  return [
    { people: people - extra, cents: base },
    { people: extra, cents: base + 1 },
  ].filter(group => group.people > 0);
}
