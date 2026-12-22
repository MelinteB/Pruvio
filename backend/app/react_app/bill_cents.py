"""Reconcile rounding on fully allocated receipt lines, never across items."""
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP


def minor(value):
    return int((Decimal(str(value or 0)) * 100).to_integral_value(rounding=ROUND_HALF_UP))


def balanced_amounts(items, assignments, *, open_bill):
    """Return cents keyed by assignment ID. Do not mutate historical or balanced splits."""
    amounts = {a.id: minor(a.amount) for a in assignments}
    if not open_bill:
        return amounts
    by_item = defaultdict(list)
    for a in assignments:
        by_item[a.receipt_item_id].append(a)
    for item in items:
        rows = by_item[item.id]
        total = minor(item.total_price)
        if len(rows) < 2 or sum(amounts[a.id] for a in rows) == total:
            continue
        if any(not a.quantity or a.quantity < 0 for a in rows):
            continue
        weights = [Decimal(str(a.quantity)) for a in rows]
        quantity = sum(weights)
        if abs(quantity - Decimal(str(item.quantity or 1))) > Decimal('0.000001'):
            continue
        # Award leftover cents to the largest remainders. Participant IDs break
        # ties consistently even when an edit replaces the assignment records.
        parts = [divmod(abs(total) * weight, quantity) for weight in weights]
        order = sorted(range(len(rows)), key=lambda i: (-parts[i][1], rows[i].participant_id, rows[i].id))
        cents = [int(p[0]) for p in parts]
        for i in order[:abs(total) - sum(cents)]:
            cents[i] += 1
        proposed = {a.id: (-cents[i] if total < 0 else cents[i]) for i,a in enumerate(rows)}
        # A larger discrepancy is not a rounding adjustment.
        if all(abs(amounts[key] - value) <= 1 for key,value in proposed.items()):
            amounts.update(proposed)
    return amounts
