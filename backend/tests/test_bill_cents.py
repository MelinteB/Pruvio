from types import SimpleNamespace as Obj
import pytest
from app.react_app.bill_cents import balanced_amounts, minor


def halves(value, amount):
    item=Obj(id=1,quantity=1,total_price=value)
    rows=[Obj(id=i,participant_id=i,receipt_item_id=1,quantity=.5,amount=amount) for i in [2,1]]
    return item,rows


@pytest.mark.parametrize('total,half,expected',[(521.17,260.58,[26059,26058]),(9.99,5,[500,499]),
                                                (.01,0,[1,0]),(-.03,-.02,[-2,-1])])
def test_half_units_preserve_line_totals(total,half,expected):
    item,rows=halves(total,half)
    for order in [rows,rows[::-1]]:
        result=balanced_amounts([item],order,open_bill=True)
        assert [result[1],result[2]]==expected
        assert sum(result.values())==minor(total)
    assert rows[0].amount==half
    assert balanced_amounts([item],rows,open_bill=False)=={1:minor(half),2:minor(half)}


def test_incomplete_and_exact_shares_are_preserved():
    item,rows=halves(.03,.01)
    item.quantity=1.5
    assert sum(balanced_amounts([item],rows,open_bill=True).values())==2
    item.quantity=1
    rows[0].amount=.02
    assert balanced_amounts([item],rows,open_bill=True)=={2:2,1:1}
    item.total_price=10
    assert balanced_amounts([item],rows,open_bill=True)=={2:2,1:1}


def test_open_bill_participant_totals_match_summary_and_a_real_cent_is_not_hidden(monkeypatch):
    from app.react_app import bill_service as service
    item,rows=halves(521.17,260.58)
    item.name='Dinner'
    item.currency='RON'
    item.source_language=item.translated_name=item.unit_price=None
    items=[item]
    participants=[Obj(id=i,display_name=str(i),role='owner' if i==1 else 'guest',status='joined',
        user_id=None,phone_number=None,selection_confirmed_at=None,reminder_message=None,reminder_at=None,
        payment_status=None,payment_method=None,paid_at=None,received_at=None,confirmed_by_user_id=None) for i in [1,2]]
    session=Obj(id=1,case_id=7,owner_user_id=None,token='demo',status='open',tip_mode='none',
        tip_value=0,currency='RON',expected_participants_count=2,settled_at=None)
    monkeypatch.setattr(service,'get_session_items',lambda *args:items)
    monkeypatch.setattr(service,'get_session_assignments',lambda *args:rows)
    monkeypatch.setattr(service,'get_joined_participants',lambda *args:participants)
    monkeypatch.setattr(service,'get_joined_participants_count',lambda *args:2)
    def summary():
        return service.get_split_bill_session_summary(None,session,ensure_translations=False)
    result=summary()
    assert result['assigned_total']==521.17 and result['remaining_total']==0
    assert sum(minor(p['total']) for p in result['participants'])==52117
    assert sum(minor(a['amount']) for a in result['items'][0]['assignments'])==52117
    assert result['can_close']
    assert [a.amount for a in rows]==[260.58,260.58]
    service._persist_balanced_amounts(Obj(flush=lambda:None),session,items)
    assert sum(minor(a.amount) for a in rows)==52117
    items.append(Obj(**{**vars(item),'id':2,'total_price':.01}))
    assert summary()['remaining_total']==.01
    assert not summary()['can_close']


def test_mixed_bill_reconciles_odd_cent_without_changing_exact_lines():
    items=[Obj(id=i,total_price=p,quantity=1) for i,p in enumerate([247.37,263.79,10.01])]
    portions=[(2,0,1),(1,1,1),(2,2,.5),(1,2,.5)]
    rows=[Obj(id=i,participant_id=pid,receipt_item_id=r,quantity=q,amount=round(q*items[r].total_price,2))
          for i,(pid,r,q) in enumerate(portions)]
    result=balanced_amounts(items,rows,open_bill=True)
    assert sum(result.values())==52117
    assert result[0]==24737 and result[1]==26379
    assert result[0]+result[2]==25237
