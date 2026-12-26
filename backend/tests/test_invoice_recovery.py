import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock
from app.react_app.payment_recovery import recover


class InvoiceRecovery(unittest.TestCase):
    def setUp(self):
        self.api = MagicMock()
        self.account = SimpleNamespace(customer_id='cus_1', subscription_id='sub_1', status='incomplete')
        self.api.subscriptions.retrieve.return_value = dict(id='sub_1', customer='cus_1',
            status='incomplete', livemode=False, latest_invoice='in_1')
        self.intent = dict(customer='cus_1', currency='ron', livemode=False, status='requires_action')
        self.rows = [dict(status='open', payment=dict(payment_intent=self.intent))]
        self.invoice = dict(id='in_1', customer='cus_1', subscription='sub_1', livemode=False,
            status='open', amount_remaining=1999, attempted=True, currency='ron',
            hosted_invoice_url='https://invoice.stripe.com/i/test', payments=dict(data=self.rows))
        self.api.invoices.retrieve.return_value = self.invoice

    def check(self):
        result = recover(self.api, 1, False, self.account, None, None, lambda x:x['subscription'], None)
        self.api.invoices.pay.assert_not_called()
        self.api.checkout.sessions.create.assert_not_called()
        return result

    def test_authentication(self):
        self.assertEqual(self.check(), dict(state='authenticate',url=self.invoice['hosted_invoice_url']))

    def test_processing(self):
        for state in ('processing','succeeded','requires_capture','requires_confirmation','unknown'):
            self.intent['status'] = state
            self.assertEqual(self.check(), dict(state='pending'))

    def test_unrelated(self):
        for key, value in [('customer','cus_other'), ('currency','usd'), ('livemode',True)]:
            old = self.intent[key]
            self.intent[key] = value
            self.assertEqual(self.check(), dict(state='review'))
            self.intent[key] = old

    def test_ambiguous(self):
        self.rows.append(self.rows[0])
        self.assertEqual(self.check(),dict(state='pending'))
        self.rows.clear()
        self.assertEqual(self.check(),dict(state='pending'))

    def test_paid(self):
        self.invoice.update(status='paid', amount_remaining=0)
        self.api.subscriptions.retrieve.return_value['status']='active'
        sync = MagicMock(return_value=1)
        result = recover(self.api,1,False,self.account,None,None,lambda x:x['subscription'],sync)
        self.assertEqual(result,dict(state='verified'))
        sync.assert_called_once()

    def test_renewal_details_for_verified_invoice_only(self):
        self.invoice.update(billing_reason='subscription_cycle', amount_remaining=1299,
                            next_payment_attempt=2000000000, collection_method='charge_automatically')
        self.assertEqual(self.check()['renewal'],dict(ron_minor=1299,retry_at=2000000000))
        self.intent['status']='requires_payment_method'
        self.assertEqual(self.check()['state'],'invoice')
        self.invoice['customer']='cus_other'
        self.assertEqual(self.check(),dict(state='review'))

    def test_no_retry_for_manual_collection(self):
        self.invoice.update(billing_reason='subscription_cycle', next_payment_attempt=2000000000,
                            collection_method='send_invoice')
        self.assertEqual(self.check()['renewal'],dict(ron_minor=1999))
        self.invoice['billing_reason']='subscription_update'
        self.assertNotIn('renewal',self.check())

    def test_no_renewal_action_while_processing(self):
        self.invoice['billing_reason']='subscription_cycle'
        self.intent['status']='processing'
        self.assertEqual(self.check(),dict(state='pending'))

    def test_return_after_interrupted_challenge(self):
        self.intent['amount'] = 1999
        for status, expected in [('requires_action','authenticate'), ('requires_action','authenticate'),
                                 ('processing','pending'), ('succeeded','pending')]:
            self.intent['status'] = status
            self.assertEqual(self.check()['state'], expected)
        self.test_paid()
        self.api.payment_intents.create.assert_not_called()
        self.api.payment_intents.confirm.assert_not_called()

    def test_reject_inconsistent_actionable_invoice(self):
        for amount in (True, None, 1999.0, -1, "1999"):
            self.invoice['amount_remaining'] = amount
            self.assertEqual(self.check(),dict(state='review'))
        self.invoice.update(amount_remaining=1999, paid=True)
        self.assertEqual(self.check(),dict(state='review'))
        self.invoice.update(paid=False, currency='usd')
        self.intent.update(currency='usd')
        self.assertEqual(self.check(),dict(state='review'))
        self.invoice.update(currency='ron')
        self.intent.update(currency='ron',amount=3999)
        self.assertEqual(self.check(),dict(state='review'))

    def test_euro_plan_can_continue_without_ron_label(self):
        self.invoice.update(currency='eur',billing_reason='subscription_cycle')
        self.intent.update(currency='eur')
        result = self.check()
        self.assertEqual(result['state'],'authenticate')
        self.assertNotIn('ron_minor',result['renewal'])
