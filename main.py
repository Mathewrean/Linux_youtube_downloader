import sys
from pathlib import Path

from PyQt6.QtCore import Qt, QRunnable, QThreadPool, QObject, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QProgressBar, QMessageBox, QRadioButton,
    QButtonGroup, QScrollArea,
)

from downloader import canonical_url, download, lookup


class WorkerSignals(QObject):
    finished = pyqtSignal()
    error = pyqtSignal(str)
    result = pyqtSignal(object)
    progress = pyqtSignal(int)
    status = pyqtSignal(str)


class SearchWorker(QRunnable):
    def __init__(self, query):
        super().__init__()
        self.query = query
        self.signals = WorkerSignals()

    @pyqtSlot()
    def run(self):
        try:
            self.signals.status.emit("Looking up videos…")
            results = lookup(self.query)
            for result in results:
                self.signals.result.emit(result)
            self.signals.status.emit(f"Found {len(results)} video(s)")
        except Exception as exc:
            self.signals.error.emit(str(exc))
        finally:
            self.signals.finished.emit()


class DownloadWorker(QRunnable):
    def __init__(self, video_url, audio_only, download_location):
        super().__init__()
        self.video_url = video_url
        self.audio_only = audio_only
        self.download_location = download_location
        self.signals = WorkerSignals()

    @pyqtSlot()
    def run(self):
        try:
            path = download(self.video_url, self.download_location,
                            audio_only=self.audio_only, progress=self.report_progress)
            self.signals.result.emit(path)
        except Exception as exc:
            self.signals.error.emit(str(exc))
        finally:
            self.signals.finished.emit()

    def report_progress(self, event):
        total = event.get("total_bytes") or event.get("total_bytes_estimate")
        if event.get("status") == "downloading" and total:
            self.signals.progress.emit(min(100, int(100 * event["downloaded_bytes"] / total)))
        elif event.get("status") == "finished":
            self.signals.status.emit("Finishing download…")


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("YouTube Downloader")
        self.resize(800, 600)

        try:
            self.setWindowIcon(QIcon("youtube_icon.png"))
        except:
            pass

        self.busy = False
        self.threadpool = QThreadPool()
        self.worker_signals = None

        # UI Elements
        self.input = QLineEdit()
        self.input.setPlaceholderText("Enter YouTube URL or search term...")
        self.input.textChanged.connect(self.check_input)
        self.input.returnPressed.connect(self.start_search)

        self.search_button = QPushButton("Search")
        self.search_button.clicked.connect(self.start_search)
        self.search_button.setShortcut("Return")

        self.download_button = QPushButton("Download")
        self.download_button.clicked.connect(self.start_download)
        self.download_button.setEnabled(False)
        self.download_button.setStyleSheet("""
            QPushButton:disabled { background-color: #cccccc; color: #666666; }
            QPushButton:enabled { background-color: #4CAF50; color: white; }
        """)

        self.audio_radio = QRadioButton("Audio Only (MP3)")
        self.video_radio = QRadioButton("Video (best available quality)")
        self.video_radio.setChecked(True)
        self.radio_group = QButtonGroup()
        self.radio_group.addButton(self.audio_radio)
        self.radio_group.addButton(self.video_radio)

        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setTextVisible(True)

        self.status = QLabel("Status: Ready")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setStyleSheet("font-weight: bold;")

        self.results_area = QVBoxLayout()
        self.results_widget = QWidget()
        self.results_widget.setLayout(self.results_area)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setWidget(self.results_widget)

        # Layout
        top_layout = QHBoxLayout()
        top_layout.addWidget(self.input, stretch=4)
        top_layout.addWidget(self.search_button, stretch=1)
        top_layout.addWidget(self.download_button, stretch=1)

        radio_layout = QHBoxLayout()
        radio_layout.addWidget(self.audio_radio)
        radio_layout.addWidget(self.video_radio)

        layout = QVBoxLayout()
        layout.addLayout(top_layout)
        layout.addLayout(radio_layout)
        layout.addWidget(self.progress_bar)
        layout.addWidget(self.status)
        layout.addWidget(self.scroll)

        container = QWidget()
        container.setLayout(layout)
        self.setCentralWidget(container)

    clean_youtube_url = staticmethod(canonical_url)

    def check_input(self):
        """Check if input is valid for downloading"""
        text = self.input.text().strip()

        is_valid_url = bool(self.clean_youtube_url(text))
        self.download_button.setEnabled(not self.busy and is_valid_url)

    def start_search(self):
        query = self.input.text().strip()
        if self.busy:
            return
        if not query:
            self.status.setText("Status: Please enter a search term.")
            return

        # Clear previous results
        self.clear_results()

        self.status.setText("Status: Processing...")
        self.set_busy(True)

        worker = SearchWorker(query)
        worker.signals.result.connect(self.display_result)
        worker.signals.error.connect(self.show_error)
        worker.signals.status.connect(self.status.setText)
        worker.signals.finished.connect(self.end_job)
        # QRunnable can be freed before queued Qt signals reach the window.
        self.worker_signals = worker.signals
        self.threadpool.start(worker)

    def clear_results(self):
        """Clear all search results"""
        while self.results_area.count():
            child = self.results_area.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

    def display_result(self, result_data):
        """Display a search result in the UI"""
        try:
            result_widget = QWidget()
            result_widget.setStyleSheet("""
                QWidget {
                    border: 1px solid #ddd;
                    border-radius: 4px;
                    padding: 5px;
                    margin: 2px;
                }
                QWidget:hover {
                    background-color: #f0f0f0;
                    border: 1px solid #ccc;
                }
            """)
            result_widget.setCursor(Qt.CursorShape.PointingHandCursor)
            layout = QHBoxLayout()
            layout.setContentsMargins(5, 5, 5, 5)

            # Video info
            info_widget = QWidget()
            info_layout = QVBoxLayout()
            info_layout.setContentsMargins(5, 0, 0, 0)

            title_label = QLabel(result_data['title'])
            title_label.setTextFormat(Qt.TextFormat.PlainText)
            title_label.setWordWrap(True)

            author_label = QLabel(f"Channel: {result_data.get('author', 'Unknown')}")
            author_label.setTextFormat(Qt.TextFormat.PlainText)
            duration = result_data['length']
            duration_label = QLabel(f"Duration: {duration//60}:{duration%60:02d}" if duration else "Duration: unknown")

            info_layout.addWidget(title_label)
            info_layout.addWidget(author_label)
            info_layout.addWidget(duration_label)
            info_widget.setLayout(info_layout)

            layout.addWidget(info_widget, stretch=1)
            result_widget.setLayout(layout)

            # Make clickable
            result_widget.mousePressEvent = lambda e: self.select_video(result_data)
            self.results_area.addWidget(result_widget)

        except Exception as e:
            print(f"Error displaying result: {e}")

    def select_video(self, video_data):
        """Handle when a video is selected from search results"""
        clean_url = self.clean_youtube_url(video_data['url'])
        if clean_url:
            self.input.setText(clean_url)
            self.check_input()
            self.status.setText(f"Status: Selected: {video_data['title']}")
        else:
            self.show_error("Invalid video URL")

    def start_download(self):
        if not self.download_button.isEnabled():
            return

        # Get the URL to download
        url = self.input.text().strip()

        # Clean and validate the URL
        clean_url = self.clean_youtube_url(url)
        if not clean_url:
            self.show_error("Invalid YouTube URL")
            return

        # Prepare for download
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.status.setText("Status: Starting download...")
        self.set_busy(True)

        # Get download location
        download_dir = str(Path.home() / "Downloads")
        audio_only = self.audio_radio.isChecked()

        # Start download worker
        worker = DownloadWorker(clean_url, audio_only, download_dir)
        worker.signals.progress.connect(self.update_progress)
        worker.signals.result.connect(self.download_complete)
        worker.signals.finished.connect(self.end_job)
        worker.signals.error.connect(self.show_error)
        worker.signals.status.connect(self.status.setText)
        # QRunnable can be freed before queued Qt signals reach the window.
        self.worker_signals = worker.signals
        self.threadpool.start(worker)

    def update_progress(self, percent):
        self.progress_bar.setValue(percent)

    def set_busy(self, busy):
        self.busy = busy
        self.input.setEnabled(not busy)
        self.search_button.setEnabled(not busy)
        self.check_input()

    @pyqtSlot()
    def end_job(self):
        self.worker_signals = None
        self.progress_bar.setVisible(False)
        self.set_busy(False)

    @pyqtSlot(object)
    def download_complete(self, path):
        self.status.setText(f"Saved: {path}")

    @pyqtSlot(str)
    def show_error(self, message):
        self.status.setText(f"Error: {message}")
        QMessageBox.critical(self, "Error", message)

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
