from datetime import date
from decimal import Decimal
from io import BytesIO
from unittest import TestCase
from unittest.mock import patch

from app.services import expense_rates as rates
from app.services.reference_fx import reference_quote


class ArchiveTests(TestCase):
    def test_bnr_multiplier_and_new_year(self):
        xml=b'''<DataSet xmlns="urn:bnr"><Body><Cube date="2025-12-31">
            <Rate currency="EUR">5.10</Rate><Rate currency="USD">4.5</Rate>
            <Rate currency="HUF" multiplier="100">1.28</Rate>
            <Rate currency="JPY" multiplier="100">3.10</Rate></Cube></Body></DataSet>'''
        old=rates.parse_archive(BytesIO(xml),'bnr')
        day=date(2026,1,1)
        with patch.object(rates,'archive',side_effect=[{date(2026,1,5):{}},old]) as fetch:
            table=rates.tables_for('bnr',{day})[day]
        self.assertEqual(fetch.call_count,2)
        self.assertEqual(table[0],'2025-12-31')
        self.assertEqual(reference_quote('100','HUF','RON',table=table)['converted'],'1.28')

    def test_ecb_cross_and_weekend(self):
        xml=b'''<Envelope><Cube><Cube time="2026-04-10">
            <Cube currency="USD" rate="1.25"/><Cube currency="RON" rate="5"/>
            <Cube currency="JPY" rate="170"/><Cube currency="GBP" rate="0.85"/>
            </Cube></Cube></Envelope>'''
        daily=rates.parse_archive(BytesIO(xml),'ecb')
        day=date(2026,4,12)
        with patch.object(rates,'archive',return_value=daily):
            table=rates.tables_for('ecb',{day})[day]
        self.assertEqual(reference_quote('4','USD','RON','ecb',table=table)['converted'],'16.00')
        self.assertEqual(table[0],'2026-04-10')

    def test_no_forward_or_stale_quote(self):
        with patch.object(rates,'archive',return_value={date(2026,5,1):{},date(2026,5,10):{}}):
            with self.assertRaises(ValueError):
                rates.tables_for('bnr',{date(2026,5,9)})

    def test_no_fallback_to_daily_on_provider_failure(self):
        with patch.object(rates,'urlopen',side_effect=TimeoutError()),patch.object(rates,'_cache',{}):
            with self.assertRaisesRegex(ValueError,'Historical rates unavailable'):
                rates.archive('bnr',2025)
