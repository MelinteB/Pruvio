"""Run from backend with python -m scripts.benchmark_receipt_photo.
Requires local Tesseract English and DejaVu fonts. No provider calls.
Each triple counts exact names, exact prices, and matching name/price lines.
"""
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageFont, ImageDraw, ImageFilter

from app.services.receipt_photo import receipt_ocr_stream


NAMES = 'ESPRESSO CAPPUCCINO WATER LEMONADE PIZZA SALAD PASTA BURGER SOUP TEA COFFEE CAKE'.split()
PRICES = '12.50 17.90 8.00 18.99 49.90 23.75 31.50 35.80 19.99 9.90 14.00 18.50'.split()


def read(data):
    result = subprocess.run(['tesseract','stdin','stdout','--psm','6'], input=data,
                            stdout=subprocess.PIPE, check=True, timeout=30)
    text = result.stdout.decode()
    lines = [line.split() for line in text.splitlines()]
    pairs = sum(any(n in line and p in line for line in lines) for n,p in zip(NAMES,PRICES))
    return np.array([sum(n in text.split() for n in NAMES),
                     sum(p in text.split() for p in PRICES), pairs])


def photo(path, kind, font_name, size, seed, noise):
    gray = Image.new('L',(810,1270),0)
    draw = ImageDraw.Draw(gray)
    font = ImageFont.truetype(font_name + '.ttf',size)
    for i,(name,price) in enumerate(zip(NAMES,PRICES)):
        y = 105 + i*88
        draw.text((24,y),f'{i%3+1} {name}',font=font,fill=255)
        draw.text((705,y),price,font=font,fill=255)
    y,x = np.mgrid[:1270,:810]
    bg = 235 if 'shadow' not in kind else 233-113*np.clip((x+y*.3-330)/460,0,1)
    ink = np.asarray(gray.filter(ImageFilter.GaussianBlur(.7)))/255
    value = bg*(1-ink*(.19 if 'faint' in kind else .85))+np.random.default_rng(seed).normal(0,noise,ink.shape)
    Image.fromarray(value.clip(0,255).astype('uint8')).save(path,quality=90)
    with receipt_ocr_stream(path) as stream:
        result = stream.read()
    return np.stack((read(path.read_bytes()),read(result)))


if __name__ == '__main__':
    total = np.zeros((2,3), dtype=int)
    with TemporaryDirectory() as directory:
        for style in [('DejaVuSansMono',31,42,3),('DejaVuSans',29,87,4)]:
            for kind in ['clean','shadow','faint','faint-shadow']:
                counts = photo(Path(directory)/'test.jpg',kind,*style)
                print(style[0], kind, counts.tolist())
                if kind != 'clean':
                    total += counts
    print('Degraded images, before and after (out of 72)',total.tolist())
