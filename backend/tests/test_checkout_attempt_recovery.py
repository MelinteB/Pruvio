from datetime import datetime, timedelta
from unittest.mock import MagicMock
from copy import deepcopy

import pytest
import stripe
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.db.database import Base
from app.models.user import User
from app.models.pruvs_billing import PruvsCheckoutAttempt, PruvsStripeCheckout
from app.react_app.checkout_attempt import start_or_resume


@pytest.fixture
def checkout(tmp_path):
    import importlib
    import pkgutil
    import app.models
    for module in pkgutil.iter_modules(app.models.__path__):
        importlib.import_module('app.models.' + module.name)
    engine = create_engine('sqlite:///' + str(tmp_path/'checkout.db'))
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(User(id=1,phone_number='+40710000001',username='fixture',name='Fixture'))
        db.commit()
        yield db, MagicMock(), {'client_reference_id':'1','metadata':{'pruvs_plan':'plus'},
                                'locale':'ro','line_items':[{'price':'price_1'}]}
    engine.dispose()


def test_retry_recovers_original_parameters_and_open_session(checkout):
    db, provider, params = checkout
    sessions = provider.v1.checkout.sessions
    remote = {}
    def create(payload, options):
        key = options['idempotency_key']
        if key not in remote:
            remote[key] = stripe.StripeObject.construct_from({
                'id':'cs_1','status':'open','livemode':False,'client_reference_id':'1',
                'url':'https://checkout.stripe.com/example','metadata':payload['metadata']},'test')
            raise TimeoutError()
        return remote[key]
    sessions.create.side_effect = create
    sessions.retrieve.side_effect = lambda sid: next(iter(remote.values()))
    with pytest.raises(HTTPException) as exc:
        start_or_resume(db,provider,1,deepcopy(params),'test')
    assert exc.value.status_code == 502
    db.close()
    attempt = db.get(PruvsCheckoutAttempt,1)
    attempt.created_at -= timedelta(minutes=45)
    db.commit()
    params['locale'] = 'en'
    result = start_or_resume(db,provider,1,params,'test')
    assert result['session_id']=='cs_1'
    assert sessions.create.call_args_list[0] == sessions.create.call_args_list[1]
    assert db.query(PruvsStripeCheckout).count()==1
    assert start_or_resume(db,provider,1,params,'test') == result
    assert sessions.create.call_count==2
    params['line_items'][0]['price']='price_2'
    with pytest.raises(HTTPException) as exc:
        start_or_resume(db,provider,1,params,'test')
    assert exc.value.status_code==409
    assert len(remote)==1


def test_old_unknown_attempt_reconciles_without_replaying_key(checkout):
    import json
    db, provider, params = checkout
    params['metadata']['pruvs_attempt']='original'
    db.add(PruvsCheckoutAttempt(user_id=1,attempt_key='original',mode='test',
        request_json=json.dumps(params),created_at=datetime.utcnow()-timedelta(days=2)))
    db.commit()
    session={'id':'cs_old','status':'complete','subscription':'sub_1','livemode':False,
             'client_reference_id':'1','metadata':params['metadata']}
    provider.v1.checkout.sessions.list.return_value.auto_paging_iter.return_value=[session]
    provider.v1.subscriptions.retrieve.return_value={'status':'active'}
    with pytest.raises(HTTPException) as exc:
        start_or_resume(db,provider,1,params,'test')
    assert exc.value.status_code==409
    provider.v1.checkout.sessions.create.assert_not_called()


def test_pre_migration_open_checkout_remains_reusable(checkout):
    db, provider, params = checkout
    db.add(PruvsStripeCheckout(user_id=1,session_id='legacy',plan='plus',price_id='price_1',
                              created_at=datetime.utcnow()-timedelta(hours=12)))
    db.commit()
    provider.v1.checkout.sessions.retrieve.return_value={'id':'legacy','status':'open',
                                                        'url':'https://checkout.stripe.com/example'}
    assert start_or_resume(db,provider,1,params,'test')['session_id']=='legacy'
    provider.v1.checkout.sessions.create.assert_not_called()
