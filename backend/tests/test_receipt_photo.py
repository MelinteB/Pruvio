import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw

from app.services.receipt_photo import receipt_ocr_stream


class ReceiptPhotoTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        env = patch.dict(os.environ, PRUVS_RECEIPT_PHOTO_ENHANCEMENT='true')
        env.start()
        self.addCleanup(env.stop)

    def receipt(self, shadow=False, ink=45):
        image = Image.new('RGB', (480, 880), 'white')
        draw = ImageDraw.Draw(image)
        for x in range(image.width):
            level = 235 - (x // 5 if shadow else 0)
            draw.line((x, 0, x, 879), fill=(level,) * 3)
            for y in range(35, 850, 36):
                if (15 < x < 280 or 390 < x < 478) and x % 9 < 4:
                    draw.line((x, y, x, y+13), fill=(max(0,level-ink),) * 3)
        return image

    def test_shadow_and_faded_prices(self):
        path = self.root / 'scan.jpg'
        self.receipt(shadow=True).save(path,quality=95)
        before = path.read_bytes()
        with receipt_ocr_stream(path) as stream:
            self.assertEqual(stream.tell(),0)
            with Image.open(stream) as result:
                self.assertEqual(result.size,(480,880))
                self.assertLess(abs(result.getpixel((20,20))-result.getpixel((470,20))),20)
                self.assertGreater(result.getpixel((470,20))-result.getpixel((470,40)),60)
        self.assertEqual(path.read_bytes(),before)
        self.assertEqual(list(self.root.iterdir()),[path])

    def test_rotation(self):
        path = self.root / 'sideways.jpg'
        exif = Image.Exif()
        exif[274] = 6
        self.receipt().save(path,exif=exif,quality=95)
        with receipt_ocr_stream(path) as stream, Image.open(stream) as result:
            self.assertEqual(result.size,(880,480))
            self.assertNotIn(274,result.getexif())

    def unchanged(self,path):
        with receipt_ocr_stream(path) as stream:
            self.assertEqual(stream.read(),path.read_bytes())

    def test_preserve_clear_blank_small_and_transparent(self):
        path = self.root / 'photo.png'
        for image in (self.receipt(ink=190), Image.new('L',(480,880),220),
                      self.receipt().resize((154,244)),self.receipt().convert('RGBA')):
            image.save(path)
            self.unchanged(path)

    def test_bypass_pdf_and_unreadable(self):
        for name in ('receipt.pdf','unknown.jpg'):
            path = self.root / name
            path.write_bytes(b'%PDF-1.6')
            self.unchanged(path)

    def test_failure_and_disable(self):
        path = self.root / 'receipt.png'
        self.receipt().save(path)
        with patch('app.services.receipt_photo._enhance',side_effect=RuntimeError('private')):
            with self.assertLogs('app.services.receipt_photo') as logs:
                self.unchanged(path)
            self.assertNotIn('private',str(logs.output))
        os.environ['PRUVS_RECEIPT_PHOTO_ENHANCEMENT']='false'
        self.unchanged(path)
