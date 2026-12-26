"""Memory-bounded vertical campaign export. Only adjacent frames are blended."""
from pathlib import Path
import subprocess
import tempfile
from PIL import Image, ImageDraw, ImageFont, ImageOps

def _story_caption(text):
    clean=' '.join(str(text or '').split()).strip()
    return clean[:72]


def _story_frame(photo, index, frame_count, caption, watermark='Pruvs Business'):
    # Vertical-first 9:16 composition for mobile campaign surfaces and social video.
    w,h=480,854
    progress=index/max(1,frame_count-1)
    zoom=1.06+0.10*progress
    direction=caption[1] if isinstance(caption,tuple) else 'right'
    caption=caption[0] if isinstance(caption,tuple) else caption
    horizontal=(.76-.42*progress) if direction=='left' else (.24+.42*progress)
    vertical=(.62+.22*progress) if direction=='up' else (.62-.22*progress)
    source=ImageOps.fit(photo,(round(w*zoom),round(h*zoom)),method=Image.Resampling.LANCZOS,
                        centering=(horizontal,vertical))
    dx,dy=source.width-w,source.height-h
    x=round(dx*progress);y=round(dy*(1-progress))
    canvas=source.crop((x,y,x+w,y+h)).convert('RGB')
    draw=ImageDraw.Draw(canvas,'RGBA')
    try:font=ImageFont.truetype('DejaVuSans-Bold.ttf',24)
    except OSError:font=ImageFont.load_default()
    draw.rounded_rectangle((24,28,210,76),radius=24,fill=(5,28,24,165))
    try:watermark_font=ImageFont.truetype('DejaVuSans-Bold.ttf',16)
    except OSError:watermark_font=ImageFont.load_default()
    label=' '.join((watermark or 'Pruvs Business').split())[:24].upper()
    draw.text((42,43),label,font=watermark_font,fill=(255,255,255,238))
    draw.rounded_rectangle((24,660,456,830),radius=22,fill=(5,28,24,194))
    lines=[];line=''
    for word in caption.split():
        candidate=(line+' '+word).strip()
        if draw.textlength(candidate,font=font)>372 and line:
            lines.append(line);line=word
        else:line=candidate
    if line:lines.append(line)
    for row,text in enumerate(lines[:3]):
        draw.text((40,687+row*34),text,font=font,fill=(255,255,255,255),stroke_width=1,stroke_fill=(0,0,0,120))
    return canvas



def story_frames(photos, payload):
    # The final edited campaign text is authoritative for visible story captions.
    # The AI storyboard only steers restrained camera movement.
    beats=[_story_caption(payload.headline),_story_caption(payload.message),_story_caption(payload.cta)]
    storyboard=payload.motion_storyboard.lower()
    if 'pan left' in storyboard or 'move left' in storyboard: direction='left'
    elif 'pan up' in storyboard or 'move up' in storyboard: direction='up'
    else: direction='right'
    total = 90
    fade = 6
    for frame_index in range(total):
        scene = frame_index * len(photos) // total
        start = (scene * total + len(photos) - 1) // len(photos)
        end = ((scene + 1) * total + len(photos) - 1) // len(photos)
        i = frame_index - start
        caption = beats[round(frame_index * 2 / (total - 1))]
        alternate = 'left' if direction == 'right' else 'right'
        movement = direction if scene % 2 == 0 else alternate
        current = _story_frame(photos[scene], i, end-start, (caption, movement), payload.watermark_text)
        if scene and i < fade:
            previous = _story_frame(photos[scene-1], 1, 2,
                (caption, alternate if scene % 2 == 0 else direction), payload.watermark_text)
            current = Image.blend(previous, current, (i+1)/(fade+1))
        yield current


def export_story(photos, payload, encoder):
    with tempfile.TemporaryDirectory(prefix='pruvs-campaign-story-') as temp:
        for i, image in enumerate(story_frames(photos, payload)):
            image.save(Path(temp)/f'frame_{i:03d}.jpg', format='JPEG', quality=88)
        output = Path(temp)/('story.gif' if payload.format=='gif' else 'story.mp4')
        args = [encoder,'-nostdin','-hide_banner','-loglevel','error','-y',
                '-threads','1','-filter_threads','1','-framerate','15','-i',str(Path(temp)/'frame_%03d.jpg')]
        if payload.format=='gif':
            args.extend(['-vf','fps=10,scale=360:-2','-loop','0'])
        else:
            args.extend(['-c:v','libx264','-threads','1','-preset','veryfast','-tune','zerolatency',
                         '-crf','21','-pix_fmt','yuv420p','-movflags','+faststart'])
        subprocess.run([*args,str(output)],check=True,timeout=45,capture_output=True)
        with output.open('rb') as result:
            return result.read(16_000_001)
