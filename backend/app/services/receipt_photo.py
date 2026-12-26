"""One transient OCR input. Never rewrite a stored receipt or its fingerprint."""
import io
import logging
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter, ImageOps

log = logging.getLogger(__name__)


def _background(sample):
    # Grayscale closing fills narrow text strokes while preserving a broad
    # shadow gradient. Two 1-D passes avoid a large 2-D neighborhood buffer.
    grid = np.asarray(sample)
    for reduce in (np.max, np.min):
        for axis in (0, 1):
            margins = [(0, 0), (0, 0)]
            margins[axis] = (5, 5)
            padded = np.pad(grid, margins, mode='edge')
            windows = np.lib.stride_tricks.sliding_window_view(padded, 11, axis=axis)
            grid = reduce(windows, axis=-1)
    return Image.fromarray(grid).filter(ImageFilter.GaussianBlur(3))


def _paper_map(gray: Image.Image):
    # Estimate the paper shade over small neighborhoods. Working at reduced
    # scale keeps the smoothing cost independent of the camera resolution.
    scale = min(1.0, 960 / max(gray.size))
    sample = gray.resize(tuple(round(d * scale) for d in gray.size), Image.Resampling.BOX)
    backdrop = _background(sample)
    shade = np.asarray(backdrop)
    diff = shade.astype(np.int16) - np.asarray(sample)
    # Ignore the surrounding table and the outer margin when judging exposure.
    y, x = (d // 10 for d in shade.shape)
    region = np.zeros_like(shade, dtype=bool)
    region[y:-y, x:-x] = True
    paper = region & (shade >= 95)
    if paper.sum() < region.sum() * .65:
        return None
    ink = diff[paper & (diff > 14)]
    if ink.size < paper.sum() * .004:
        return None
    strength = float(np.percentile(ink, 90))
    low, high = np.percentile(shade[paper], (10, 90))
    if high - low < 26 and strength >= 90:
        return None
    return backdrop, min(3.0, max(1.0, 145 / strength))


def _enhance(gray: Image.Image):
    estimate = _paper_map(gray)
    if estimate is None:
        return None
    backdrop, gain = estimate
    backdrop = backdrop.resize(gray.size, Image.Resampling.BILINEAR)
    # Smooth tonal adjustment (no binary threshold). Retain fine punctuation
    # and keep some original luminance so solid marks stay dark.
    for y in range(0, gray.height, 128):
        box = (0, y, gray.width, min(gray.height, y + 128))
        pixels = np.asarray(gray.crop(box), dtype=np.float32)
        paper = np.maximum(90, np.asarray(backdrop.crop(box), dtype=np.float32))
        contrast = np.maximum(0, paper - pixels - 4)
        corrected = 252 - contrast * np.clip(235 / paper * gain, 1, 6.0)
        result = np.minimum(np.clip(corrected, 0, 255), pixels * 2.2 + 10)
        gray.paste(Image.fromarray(result.astype(np.uint8)), box)
    return gray.filter(ImageFilter.GaussianBlur(.6)) if gain > 2 else gray


def receipt_ocr_stream(path: Path):
    """Return a seekable stream for one provider call, with original-byte fallback."""
    if (path.suffix.lower() not in {'.jpg', '.jpeg', '.webp', '.png'}
            or os.getenv('PRUVS_RECEIPT_PHOTO_ENHANCEMENT', 'true').lower() != 'true'):
        return path.open('rb')
    try:
        with Image.open(path) as source:
            if (source.format in {'JPEG','PNG','WEBP'} and source.mode in {'L','RGB'}
                    and 'transparency' not in source.info and not getattr(source, 'is_animated', False)
                    and min(source.size) >= 240 and max(source.size) <= 10000
                    and source.width * source.height <= 12_000_000):
                gray = source.convert('L')
                ImageOps.exif_transpose(gray, in_place=True)
                enhanced = _enhance(gray)
                if enhanced is not None:
                    stream = io.BytesIO()
                    enhanced.save(stream, 'JPEG', quality=96, optimize=False)
                    if stream.tell() <= 10 * 1024 * 1024:
                        stream.seek(0)
                        return stream
                    stream.close()
    except Exception as exc:
        # Receipt contents, paths and metadata should never appear in logs.
        log.warning('Receipt enhancement skipped (%s)', type(exc).__name__)
    return path.open('rb')


def retry_stream(path: Path, *, band=None):
    """Second pass for small print. Remove empty sides only with word-box evidence."""
    if (path.suffix.lower() in {'.jpg', '.jpeg', '.webp', '.png'}
            and os.getenv('PRUVS_RECEIPT_PHOTO_ENHANCEMENT', 'true').lower() == 'true'):
        try:
            with Image.open(path) as source:
                if (min(source.size) >= 240 and max(source.size) <= 10000
                        and source.width * source.height <= 6_000_000
                        and not getattr(source, 'is_animated', False)):
                    gray = ImageOps.exif_transpose(source.convert('L'))
                    if band and gray.height>gray.width:
                        left,right=band
                        gray=gray.crop((int(gray.width*left),0,min(gray.width,int(gray.width*right)+1),gray.height))
                        gray=_enhance(gray) or gray
                    scale = min(2.5, 3600 / max(gray.size), (6_000_000/(gray.width*gray.height))**.5)
                    if scale > 1.1:
                        gray = gray.resize(tuple(round(d*scale) for d in gray.size), Image.Resampling.LANCZOS)
                    sharp = gray.filter(ImageFilter.UnsharpMask(radius=2, percent=165, threshold=2))
                    stream = io.BytesIO()
                    sharp.save(stream, 'JPEG', quality=96)
                    if stream.tell() <= 10*1024*1024:
                        stream.seek(0)
                        return stream
                    stream.close()
        except Exception as exc:
            log.warning('Receipt retry enhancement skipped (%s)', type(exc).__name__)
    return path.open('rb')
