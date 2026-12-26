import os
import unittest
from unittest.mock import patch, MagicMock

from app.services import receipt_vision as v


def item(name, total, qty='1', unit=None, discount=False):
    return v.Line(name=name,quantity=qty,unit_price=unit or total,total=total,discount=discount)


class VisionTest(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {'OPENAI_API_KEY':'fake','OPENAI_RECEIPT_VERIFY_ENABLED':'true'})
        env.start()
        self.addCleanup(env.stop)
        self.receipt = dict(provider='azure_receipt',is_valid=False,currency='RON',receipt_total=28.97,
            items=[dict(name='Mozzarella', quantity=1, unit_price=4.99,total_price=18.99),
                   dict(name='Budinca',quantity=1,unit_price=4.99,total_price=4.99)])
        self.reading = v.Reading(currency='RON',total='28.97',complete=True,items=[
            item('Mozzarella','18.99'),item('Budinca','4.99'),item('Budinca','4.99')])

    def test_selective(self):
        with patch.object(v,'_read') as call:
            for changes in [dict(is_valid=True),dict(provider='openai_receipt'),dict(receipt_total=0)]:
                self.assertIsNone(v.second_read(b'file',{**self.receipt,**changes}))
            with patch.dict(os.environ,{'OPENAI_API_KEY':''}):
                self.assertIsNone(v.second_read(b'file',self.receipt))
            with patch.dict(os.environ,{'OPENAI_RECEIPT_VERIFY_ENABLED':'false'}):
                self.assertIsNone(v.second_read(b'file',self.receipt))
            call.assert_not_called()

    def test_repeated_items_and_shifted_price(self):
        with patch.object(v,'_read',return_value=self.reading) as call:
            rows=v.second_read(b'file',self.receipt)
            call.assert_called_once_with(b'file','fake')
        self.assertEqual([r['verify'] for r in rows],[True,False,True])
        self.assertEqual(self.receipt['items'][0]['unit_price'],4.99)

    def test_disagree_or_incomplete(self):
        for changes in [dict(complete=False),dict(currency='EUR'),dict(total='28.96'),
                        dict(items=[]),dict(items=[item('A','28.96')]),
                        dict(items=[item('A','28.97',unit='28.96')]),
                        dict(items=[item('A','28.97',qty='0')]),
                        dict(items=[item('A','28.97',unit='NaN')])]:
            with patch.object(v,'_read',return_value=self.reading.model_copy(update=changes)):
                self.assertIsNone(v.second_read(b'file',self.receipt))

    def test_timeout_keeps_azure(self):
        with patch.object(v,'_read',side_effect=TimeoutError) as call:
            self.assertIsNone(v.second_read(b'file',self.receipt))
            self.assertEqual(call.call_count,1)

    def test_weight_deposit_and_voucher(self):
        self.reading.items=[item('Rice','30.00','1,500','20.00'),item('SGR','0.50'),
                            item('Voucher','1.53',discount=True)]
        rows=v.reconcile(self.receipt,self.reading)
        self.assertEqual([r['total_price'] for r in rows],[30,.5,-1.53])

    def test_api_receives_no_azure_data(self):
        sdk=MagicMock()
        parse=sdk.OpenAI.return_value.__enter__.return_value.responses.parse
        parse.return_value.status='completed'
        parse.return_value.output_parsed=self.reading
        with patch.dict('sys.modules',{'openai':sdk}):
            self.assertTrue(v.second_read(b'\xff\xd8\xffimage',self.receipt))
        args=parse.call_args.kwargs
        self.assertFalse(args['store'])
        self.assertNotIn('Mozzarella',str(args))
        self.assertEqual(args['input'][0]['content'][0]['type'],'input_image')
        self.assertEqual(sdk.OpenAI.call_args.kwargs['max_retries'],0)

    def test_long_photo_details_preserve_orientation_and_overlap(self):
        import base64, io
        from PIL import Image
        image = Image.new("L", (400, 1200), 255)
        image.paste(0, (0, 575, 400, 625))
        stream = io.BytesIO()
        image.save(stream, "PNG")
        hint, top, bottom = v._long_details(stream.getvalue())
        self.assertEqual(hint["type"], "input_text")
        for part, position in [(top, 10/11), (bottom, 1/11)]:
            data = base64.b64decode(part["image_url"].split(",")[1])
            with Image.open(io.BytesIO(data)) as crop:
                self.assertLessEqual(crop.height, 1650)
                self.assertLess(crop.getpixel((60, round(position*crop.height))), 15)

    def test_no_extra_views_for_short_photo_or_damaged_file(self):
        import io
        from PIL import Image
        stream = io.BytesIO()
        Image.new("L", (900, 1100)).save(stream, "PNG")
        self.assertEqual(v._long_details(stream.getvalue()), [])
        self.assertEqual(v._long_details(b"broken"), [])

    def test_isolated_repeat_requires_azure_run_and_exact_total(self):
        names = ['Juice','Tea','Coffee','Water','Eggs','Milk','Milk','Milk','Book','Oil','Bread','Soap']
        prices = [1,2,3,4,5,6,6,6,9,10,11,12]
        result = dict(receipt_total=sum(prices),currency='RON',
                      items=[dict(name=n,total_price=p) for n,p in zip(names,prices)])
        lines = [item(n,str(p)) for n,p in zip(names,prices)]
        lines[6] = item('Milk','9')
        draft = v.Reading(currency='RON',total=str(sum(prices)),complete=False,items=lines)
        self.assertIsNone(v.reconcile(result,draft))
        rows = v.long_review(result,draft)
        self.assertEqual([r['total_price'] for r in rows],prices)
        self.assertTrue(all(r['verify'] for r in rows))
        self.assertFalse(draft.complete)
        self.assertEqual(draft.items[6].total,'9')
        self.assertIsNone(v.long_review(result,draft.model_copy(update=dict(currency='EUR'))))
        self.assertIsNone(v.long_review(result,draft.model_copy(update=dict(total='234'))))
        self.assertIsNone(v.long_review(dict(result,items=result['items'][6:]),draft))
        result['items'][5]['total_price']=4
        self.assertIsNone(v.long_review(result,draft))
