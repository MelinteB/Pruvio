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
