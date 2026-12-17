"""Drive the same Download button used on the desktop."""
import os
import unittest
from pathlib import Path
from time import monotonic, sleep
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication
from main import MainWindow


class DownloadWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_completion_reaches_window_after_worker_finishes(self):
        window = MainWindow()
        window.input.setText("https://youtu.be/H-YfH5ZepQU")
        with patch("main.download", return_value=Path("test.mkv")) as download:
            window.download_button.click()
            self.assertTrue(window.threadpool.waitForDone(3000))
            deadline = monotonic() + 2
            while window.busy and monotonic() < deadline:
                self.app.processEvents()
                sleep(.01)
            self.assertEqual(window.status.text(), "Saved: test.mkv")
            self.assertTrue(window.download_button.isEnabled())
            self.assertEqual(download.call_args.args[0],
                             "https://www.youtube.com/watch?v=H-YfH5ZepQU")
