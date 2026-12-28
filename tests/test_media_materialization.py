from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from a3_media_probe import materialize_probe


class MediaMaterializationTests(unittest.TestCase):
    def test_missing_local_media_is_not_treated_as_downloaded(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "from-drive.mp4"
            with self.assertRaisesRegex(FileNotFoundError, "connector metadata is not a downloaded file"):
                materialize_probe(path, "video")

    def test_file_uri_is_rejected_as_nonlocal_media(self):
        with self.assertRaisesRegex(ValueError, "not a URI"):
            materialize_probe(Path("file:///tmp/source.wav"), "narration")

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg tools unavailable")
    def test_real_local_synthetic_media_reports_size_hash_streams_and_duration(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            video = root / "video.mp4"
            narration = root / "narration.wav"
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                            "color=c=black:s=32x32:r=10:d=0.3", "-an", "-c:v", "libx264",
                            "-pix_fmt", "yuv420p", "-y", str(video)], check=True, timeout=20)
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                            "anullsrc=r=16000:cl=mono:d=0.3", "-c:a", "pcm_s16le", "-y",
                            str(narration)], check=True, timeout=20)
            v = materialize_probe(video, "video")
            a = materialize_probe(narration, "narration")
            self.assertGreater(v["size_bytes"], 0)
            self.assertEqual(len(v["sha256"]), 64)
            self.assertGreater(v["duration_seconds"], 0)
            self.assertIn("video", {s["codec_type"] for s in v["streams"]})
            self.assertIn("audio", {s["codec_type"] for s in a["streams"]})


if __name__ == "__main__":
    unittest.main()
