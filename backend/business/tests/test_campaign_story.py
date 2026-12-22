"""Generate and inspect real videos without network or merchant data."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from types import SimpleNamespace
import unittest

from PIL import Image
from business.campaign_story import export_story


class StoryTests(unittest.TestCase):
    def test_story(self):
        import imageio_ffmpeg
        for count,kind in [(2,'mp4'),(5,'mp4'),(3,'gif')]:
            with self.subTest(count=count, kind=kind), tempfile.TemporaryDirectory() as temp:
                photos=[Image.new('RGB',(800,480),color)
                        for color in ['red','blue','green','yellow','white'][:count]]
                payload=SimpleNamespace(format=kind,headline='Gustul dimineții',
                    message='Doar achizițiile confirmate de comerciant contează.',
                    cta='Înscrie-te',watermark_text='Pruvs Business',motion_storyboard='pan left')
                path=Path(temp)/('story.'+kind)
                path.write_bytes(export_story(photos,payload,imageio_ffmpeg.get_ffmpeg_exe()))
                self.assertTrue(0<path.stat().st_size<=16_000_000)
                metadata=json.loads(subprocess.check_output([shutil.which('ffprobe'),'-v','error',
                    '-show_streams','-of','json',str(path)]))['streams'][0]
                self.assertEqual(metadata['codec_name'],'h264' if kind=='mp4' else 'gif')
                self.assertEqual(int(metadata['nb_frames']),90 if kind=='mp4' else 60)
                self.assertAlmostEqual(float(metadata['duration']),6,places=1)
                self.assertGreater(metadata['height'],metadata['width'])
