import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

MODULE_PATH = Path(__file__).resolve().parents[1] / "Floppy" / "photos.py"
spec = importlib.util.spec_from_file_location("floppy_photos", MODULE_PATH)
photos = importlib.util.module_from_spec(spec)
spec.loader.exec_module(photos)


class PhotosImportTests(unittest.TestCase):
    def test_empty_destination_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "source"
            source.mkdir()
            with self.assertRaisesRegex(RuntimeError, "destination est vide"):
                photos.run_import({"sources": [str(source)], "destination": " "}, gui=False)

    def test_cached_source_is_copied_again_when_destination_was_deleted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source"
            destination = root / "library"
            source.mkdir()
            destination.mkdir()
            media = source / "clip.mp4"
            media.write_bytes(b"video test")
            digest = photos.sha256(media)
            index = {
                "hashes": {digest: "2026/2026-01/clip.mp4"},
                "sources": {
                    str(media.resolve()): {
                        "fingerprint": f"{media.stat().st_size}:{int(media.stat().st_mtime)}",
                        "hash": digest,
                    }
                },
            }
            photos.save_index(destination / "photos-index.json", index)
            with patch.object(photos, "LOG_PATH", root / "photos.log"):
                result = photos.run_import(
                    {"sources": [str(source)], "destination": str(destination), "open_album": False},
                    gui=False,
                )
            self.assertEqual(result, 0)
            media_date = photos.get_media_date(media)
            expected = destination / f"{media_date:%Y}" / f"{media_date:%Y-%m}" / "clip.mp4"
            self.assertTrue(expected.is_file())


if __name__ == "__main__":
    unittest.main()
