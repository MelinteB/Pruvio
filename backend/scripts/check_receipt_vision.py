"""Manual deployment smoke check with a synthetic image, no database access."""
import io
import os
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PIL import Image, ImageDraw, ImageFont
from app.services.receipt_vision import second_read


def check():
    if not os.getenv('OPENAI_API_KEY','').strip():
        return 'missing_key'
    if os.getenv('OPENAI_RECEIPT_VERIFY_ENABLED','true').strip().lower() not in ('1','true','yes','on'):
        return 'disabled'
    image=Image.new('RGB',(800,510),'white')
    d=ImageDraw.Draw(image)
    font=ImageFont.load_default(size=34)
    for i,line in enumerate(['DEMO SHOP     RON','1,000 BUC x 18,99','Mozzarella              18,99 B',
                             '1,000 BUC x 4,99','Budinca                    4,99 B',
                             '1,000 BUC x 4,99','Budinca                    4,99 B','TOTAL RON              28,97']):
        d.text((40,20+58*i),line,fill='black',font=font)
    buf=io.BytesIO()
    image.save(buf,'PNG')
    sample = dict(provider='azure_receipt',is_valid=False,currency='RON',receipt_total=28.97,
                  items=[dict(name='Mozzarella',quantity=1,unit_price=4.99,total_price=18.99)])
    rows=second_read(buf.getvalue(),sample)
    if not rows:
        return 'no_proposal'
    return ('passed' if [r['total_price'] for r in rows]==[18.99,4.99,4.99]
            and rows[0]['verify'] else 'unexpected_rows')


if __name__ == '__main__':
    print('Synthetic receipt vision check:',check())
