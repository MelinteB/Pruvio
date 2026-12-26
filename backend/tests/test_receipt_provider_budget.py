import os
from types import SimpleNamespace as Record
from unittest import TestCase
from unittest.mock import MagicMock, patch
from app.services import azure_receipt_direct_service as service


class ProviderBudget(TestCase):
    def scan(self, target, key='demo', data=b'\xff\xd8\xffimage'):
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = Record(id=1, case_id=2)
        db.query.return_value.filter.return_value.all.return_value = []
        item = Record(name='Rice', currency='RON', quantity=1, unit_price=4, total_price=4)
        provider = MagicMock(last_pages=[], last_raw_content='')
        provider.process_document.return_value = Record(items=[item,item], receipt_total=target,
            provider='azure_receipt', currency='RON', merchant_name='Store', provider_confidence=.8)
        with (patch.dict(os.environ, OPENAI_API_KEY=key, OPENAI_RECEIPT_VERIFY_ENABLED='true'),
              patch.object(service,'AzureReceiptOCRProvider',return_value=provider),
              patch.object(service,'model_to_dict',return_value={}),
              patch.object(service,'_openai_receipt_fallback_enabled',return_value=False),
              patch.object(service,'ExternalOCRRequest',side_effect=lambda **kw: Record(id=1,**kw)),
              patch.object(service,'ReceiptItem',side_effect=lambda **kw: Record(id=1,created_at=None,**kw)),
              patch.object(service,'translate_receipt_item_names',return_value=Record(
                  error=None,translated_names={},source_language='en')) as translate):
            result = service.process_document_with_azure_receipt_direct(db,1,review_data=data)
        return result['is_valid'], provider.process_document.call_count, translate.call_args_list

    def test_valid_scan_translates_distinct_names_once(self):
        valid, calls, translations = self.scan(8)
        self.assertTrue(valid)
        self.assertEqual(calls,1)
        self.assertEqual([c.args[0] for c in translations],[['Rice']])

    def test_invalid_guided_scan_skips_retry_and_translation(self):
        self.assertEqual(self.scan(10),(False,1,[]))

    def test_retain_retry_without_vision_or_guided_review(self):
        for options in [dict(key=''),dict(data=None),dict(data=b'unsupported')]:
            self.assertEqual(self.scan(10,**options),(False,2,[]))
