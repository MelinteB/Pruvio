"""Read-only aggregation and typed filters for the Core admin workspace."""
import json
from datetime import datetime, time, timedelta, timezone
from typing import Literal

from pydantic import BaseModel, ValidationError
from sqlalchemy import Boolean, DateTime, Float, Integer, String, Text, cast, func, or_


class Condition(BaseModel, extra='forbid'):
    field: str
    operator: Literal['eq', 'contains', 'gte', 'lte', 'empty']
    value: str = ''


def escaped_like(value):
    return value.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')


def filter_records(query, visible, search, field, value, conditions, convert):
    if search.strip():
        needle = '%' + escaped_like(search.strip()) + '%'
        searchable = [c for c in visible.values() if isinstance(c.type, (String, Text, Integer, Float, Boolean, DateTime))]
        if searchable:
            query = query.filter(or_(*(cast(c, String).ilike(needle, escape='\\') for c in searchable)))
    if field:
        if field not in visible:
            raise ValueError('Invalid filter field.')
        query = query.filter(cast(visible[field], String) == value)

    try:
        raw = json.loads(conditions) if conditions else []
        if not isinstance(raw, list) or len(raw) > 5:
            raise ValueError
        filters = [Condition.model_validate(item) for item in raw]
    except (ValueError, ValidationError) as error:
        raise ValueError('Provide up to five valid filters.') from error

    for condition in filters:
        column = visible.get(condition.field)
        if column is None:
            raise ValueError('Invalid filter field.')
        operator, value = condition.operator, condition.value
        if operator == 'empty':
            query = query.filter(column.is_(None))
            continue
        if not value.strip() or len(value) > 500:
            raise ValueError('Enter a filter value between 1 and 500 characters.')
        if operator == 'contains':
            if not isinstance(column.type, (String, Text)):
                raise ValueError('Contains is available for text fields.')
            query = query.filter(column.ilike('%' + escaped_like(value) + '%', escape='\\'))
            continue
        if operator in ('gte', 'lte') and not isinstance(column.type, (Integer, Float, DateTime)):
            raise ValueError('Range filters require a date or number.')
        if isinstance(column.type, Boolean):
            if value not in ('true', 'false'):
                raise ValueError('Choose Yes or No.')
            value = value == 'true'
        try:
            typed = convert(column, value)
            day_end = datetime.combine(typed.date(), time.max, typed.tzinfo) if isinstance(typed, datetime) and len(value) == 10 else None
        except (ValueError, TypeError, OverflowError) as error:
            raise ValueError('Enter a valid filter value for the selected field.') from error
        if operator == 'gte':
            predicate = column >= typed
        elif operator == 'lte':
            predicate = column <= (day_end or typed)
        elif day_end is not None:
            predicate = column.between(typed, day_end)
        else:
            predicate = column == typed
        query = query.filter(predicate)
    return query


def sort_records(query, visible, primary_key, sort, direction):
    if not sort:
        return query.order_by(primary_key.desc() if direction == 'desc' else primary_key.asc())
    column = visible.get(sort)
    if column is None:
        raise ValueError('Invalid sort field.')
    order = column.desc() if direction == 'desc' else column.asc()
    if column is primary_key:
        return query.order_by(order)
    return query.order_by(order.nulls_last(), primary_key.desc())


def day_window(days):
    today = datetime.now(timezone.utc).date()
    start = today - timedelta(days=days - 1)
    return datetime.combine(start, time.min), [str(start + timedelta(days=i)) for i in range(days)]


def activity_summary(db, models, days):
    start, dates = day_window(days)
    datasets = {}
    for model in models:
        date = func.date(model.created_at)
        dated = db.query(date, func.count()).filter(model.created_at >= start).group_by(date)
        counts = {str(day): count for day, count in dated}
        statuses = []
        if hasattr(model, 'status'):
            rows = db.query(model.status, func.count()).group_by(model.status).order_by(func.count().desc())
            statuses = [{'status': status or '', 'count': count} for status, count in rows]
            total = sum(row['count'] for row in statuses)
        else:
            total = db.query(model).count()
        datasets[model.__tablename__] = {
            'total': total, 'statuses': statuses,
            'daily': [counts.get(day, 0) for day in dates],
        }
    return {'days': days, 'dates': dates, 'datasets': datasets}


def acquisition_rows(invoices, linked_accounts, subscription_id, read, identifier, dt, start, *, live):
    """Match positive paid initial invoices to the known Core customer and subscription."""
    rows = []
    seen = set()
    for invoice in invoices:
        if (read(invoice, 'status') != 'paid' or read(invoice, 'billing_reason') != 'subscription_create'
                or read(invoice, 'livemode') is not live or read(invoice, 'paid_out_of_band') is True):
            continue
        amount = read(invoice, 'amount_paid', 0)
        if not isinstance(amount, int) or amount <= 0:
            continue
        sid = subscription_id(invoice)
        account = linked_accounts.get(sid)
        if not account or sid in seen or identifier(read(invoice, 'customer')) != account.customer_id:
            continue
        paid_at = dt(read(read(invoice, 'status_transitions'), 'paid_at'))
        if not paid_at or paid_at < start:
            continue
        seen.add(sid)
        metadata = read(read(read(invoice, 'parent'), 'subscription_details'), 'metadata')
        original_plan = read(metadata, 'pruvs_plan')
        rows.append({
            'user_id': account.user_id, 'paid_day': str(paid_at.date()),
            'plan': original_plan if original_plan in ('plus', 'business') else None,
            'amount_minor': amount, 'currency': read(invoice, 'currency'),
        })
    return rows
