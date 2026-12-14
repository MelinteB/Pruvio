from datetime import datetime
import json
from types import SimpleNamespace

import pytest
from sqlalchemy import DateTime, Integer, String, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from app.react_app.admin_reporting import acquisition_rows, activity_summary, filter_records, sort_records


class Base(DeclarativeBase):
    pass


class Sample(Base):
    __tablename__ = 'admin_reporting_example'
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    secret: Mapped[str] = mapped_column(String)


@pytest.fixture
def db():
    engine = create_engine('sqlite://')
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add_all([
            Sample(id=1, name='100% Bakery', status='active', created_at=datetime(2026, 12, 9, 23, 45), secret='x'),
            Sample(id=2, name='100x Bakery', status='active', created_at=datetime(2026, 12, 9, 8), secret='y'),
            Sample(id=3, name='100% Cafe', status='blocked', created_at=datetime(2026, 12, 8, 8), secret='z'),
        ])
        session.commit()
        yield session
    engine.dispose()


def typed(column, value):
    if isinstance(column.type, DateTime):
        return datetime.fromisoformat(value)
    return column.type.python_type(value)


def test_combined_record_filters_escape_wildcards_and_include_the_last_day(db):
    visible = {column.name: column for column in Sample.__table__.columns if column.name != 'secret'}
    conditions = json.dumps([
        {'field': 'name', 'operator': 'contains', 'value': '100%'},
        {'field': 'status', 'operator': 'eq', 'value': 'active'},
        {'field': 'created_at', 'operator': 'lte', 'value': '2026-12-09'},
    ])
    query = filter_records(db.query(Sample), visible, 'Bakery', '', '', conditions, typed)
    assert [row.id for row in query] == [1]
    ordered = sort_records(db.query(Sample), visible, Sample.__table__.c.id, 'created_at', 'asc')
    assert [row.id for row in ordered] == [3, 2, 1]
    with pytest.raises(ValueError, match='Invalid filter'):
        filter_records(db.query(Sample), visible, '', '', '',
                       '[{"field":"secret","operator":"eq","value":"x"}]', typed)
    with pytest.raises(ValueError, match='Invalid sort'):
        sort_records(db.query(Sample), visible, Sample.__table__.c.id, 'secret', 'asc')


def test_activity_uses_complete_status_totals_and_zero_fills_days(db, monkeypatch):
    monkeypatch.setattr('app.react_app.admin_reporting.day_window',
                        lambda _: (datetime(2026, 12, 7), ['2026-12-07', '2026-12-08', '2026-12-09']))
    dataset = activity_summary(db, (Sample,), 3)['datasets'][Sample.__tablename__]
    assert dataset == {'total': 3, 'statuses': [{'status': 'active', 'count': 2},
                                                {'status': 'blocked', 'count': 1}], 'daily': [0, 1, 2]}


@pytest.mark.parametrize('live', [True, False])
def test_initial_invoices_match_core_subscription_and_mode(live):
    account = SimpleNamespace(user_id=8, customer_id='cus_core')
    valid = dict(id='in_initial', status='paid', billing_reason='subscription_create', livemode=live,
                 amount_paid=1999, currency='ron', customer='cus_core', subscription='sub_core',
                 status_transitions={'paid_at': 1765324800},
                 parent={'subscription_details': {'metadata': {'pruvs_plan': 'plus'}}})
    candidates = [
        dict(valid, billing_reason='subscription_cycle'), dict(valid, amount_paid=0),
        dict(valid, paid_out_of_band=True), dict(valid, customer='cus_business'),
        dict(valid, subscription='sub_old'), dict(valid, livemode=not live, amount_paid=8888), valid, valid,
    ]
    read = lambda value, key, default=None: (value or {}).get(key, default)
    rows = acquisition_rows(candidates, {'sub_core': account}, lambda invoice: invoice['subscription'],
                            read, str, lambda ts: datetime.utcfromtimestamp(ts),
                            datetime(2025, 12, 1), live=live)
    assert rows == [{'user_id': 8, 'paid_day': '2025-12-10', 'plan': 'plus',
                     'amount_minor': 1999, 'currency': 'ron'}]
