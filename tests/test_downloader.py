import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import downloader

URL = "https://www.youtube.com/watch?v=H-YfH5ZepQU"


class DownloaderTests(unittest.TestCase):
    def test_video_urls(self):
        for value in (URL + "&list=playlist", "youtu.be/H-YfH5ZepQU?t=3",
                      "https://m.youtube.com/shorts/H-YfH5ZepQU"):
            self.assertEqual(downloader.canonical_url(value), URL)

    def test_rejects_non_video_urls(self):
        for value in ("https://youtube.com.evil.test/watch?v=H-YfH5ZepQU",
                      "https://example.test/?youtube.com", "https://youtu.be/bad",
                      "https://user@youtube.com/watch?v=H-YfH5ZepQU",
                      "https://www.youtube.com/playlist?list=foo"):
            self.assertIsNone(downloader.canonical_url(value))

    @patch("downloader.shutil.which", return_value="/usr/bin/ffmpeg")
    @patch("downloader.YoutubeDL")
    def test_best_download_merges_streams_and_returns_finished_path(self, ydl, _which):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "Final.mkv"

            def simulate(_url, *, download):
                self.assertTrue(download)
                opts = ydl.call_args.args[0]
                self.assertEqual(opts["format"], "bestvideo*+bestaudio/best")
                self.assertEqual(opts["format_sort"][:2], ["res", "fps"])
                path.write_bytes(b"finished")
                opts["post_hooks"][0](str(path))

            ydl.return_value.__enter__.return_value.extract_info.side_effect = simulate
            self.assertEqual(downloader.download(URL, directory), path)

    @patch("downloader.shutil.which", return_value="/usr/bin/ffmpeg")
    @patch("downloader.YoutubeDL")
    def test_no_false_success_or_fake_mp3(self, ydl, _which):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(RuntimeError, "finished file"):
                downloader.download(URL, directory, audio_only=True)
            self.assertEqual(ydl.call_args.args[0]["postprocessors"][0]["preferredcodec"], "mp3")

    @patch("downloader.shutil.which", return_value=None)
    def test_missing_ffmpeg_errors_before_network(self, _which):
        with self.assertRaisesRegex(RuntimeError, "FFmpeg"):
            downloader.download(URL, ".")
