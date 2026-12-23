import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

import generate_doc as doc


class PipelineTests(unittest.TestCase):
    def test_exact_ten_minutes(self):
        for n in range(1, 13):
            plan = doc.timeline([90 + i % 4 * 5 for i in range(n)], 600)
            self.assertEqual(len(plan), n)
            self.assertTrue(all(frames >= 120 and shots > 0 for frames, shots in plan))
            self.assertEqual(sum(f + k * 210 for f, k in plan), 18000)

    def test_captions(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(doc, "OUT", Path(folder)):
            words = [(4.12, 4.44, "The"), (4.45, 4.88, "empire")]
            doc.subtitles(words, False)
            doc.subtitles(words, True)
            self.assertIn("00:00:04,450 --> 00:00:04,880", (doc.OUT / "words.srt").read_text())
            self.assertIn(
                "00:00:04,120 --> 00:00:04,880\nThe empire",
                (doc.OUT / "documentary.srt").read_text(),
            )

    def test_no_stock_key(self):
        with patch.dict(os.environ, {}, clear=True), patch.object(doc, "api") as api:
            self.assertEqual(doc.pixabay({}, None, 1, set(), []), [])
            api.assert_not_called()

    def test_commons_license_filter(self):
        pages = []
        for index, license_name in enumerate(["CC BY-SA 4.0", "Public domain"]):
            info = {
                "url": str(index),
                "descriptionurl": "source",
                "mime": "image/jpeg",
                "width": 1920,
                "height": 1080,
                "extmetadata": {"LicenseShortName": {"value": license_name}},
            }
            pages.append({"index": index, "imageinfo": [info]})
        image = io.BytesIO()
        Image.new("RGB", (1920, 1080)).save(image, "JPEG")
        image.seek(0)
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(doc, "api", return_value={"query": {"pages": pages}}),
            patch.object(doc.time, "sleep"),
            patch.object(doc, "download", return_value=image) as download,
        ):
            sources = []
            doc.commons(
                {"title": "Test", "commons": ["Delhi"], "region": "India"},
                Path(folder),
                1,
                set(),
                sources,
            )
            download.assert_called_once_with("1", "upload.wikimedia.org", 28)
            self.assertEqual(sources[0]["license"], "public domain")
