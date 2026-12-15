"""Private company logos. Store only bounded, re-encoded raster pixels."""
import base64
import binascii
from io import BytesIO

from PIL import Image, ImageOps

MAX_BYTES = 2 * 1024 * 1024
PREFIX = 'data:image/png;base64,'
FORMATS = {'data:image/png;base64': 'PNG', 'data:image/jpeg;base64': 'JPEG',
           'data:image/webp;base64': 'WEBP'}
INVALID = 'Choose a valid, non-animated PNG, JPEG or WebP logo up to 2 MB and 12 megapixels.'


def normalize_logo(value):
    if value is None or value == '':
        return None
    if not isinstance(value, str) or len(value) > 4 * ((MAX_BYTES + 2) // 3) + 32:
        raise ValueError(INVALID)
    header, _, payload = value.partition(',')
    if header not in FORMATS:
        raise ValueError(INVALID)
    try:
        raw = base64.b64decode(payload, validate=True)
        if not raw or len(raw) > MAX_BYTES:
            raise ValueError(INVALID)
        with Image.open(BytesIO(raw), formats=[FORMATS[header]]) as image:
            if image.width * image.height > 12_000_000 or getattr(image, 'is_animated', False):
                raise ValueError(INVALID)
            image.thumbnail((640, 640), Image.Resampling.LANCZOS)
            logo = ImageOps.exif_transpose(image).convert('RGBA')
            logo.thumbnail((640, 240), Image.Resampling.LANCZOS)
            logo.info.clear()
            while True:
                out = BytesIO()
                logo.save(out, format='PNG')
                if out.tell() <= 150 * 1024:
                    return PREFIX + base64.b64encode(out.getvalue()).decode('ascii')
                logo.thumbnail((max(1, logo.width * 3 // 4), max(1, logo.height * 3 // 4)))
    except (binascii.Error, ValueError, OSError, SyntaxError, EOFError, Image.DecompressionBombError) as exc:
        raise ValueError(INVALID) from exc
