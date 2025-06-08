import sys
import json
import requests
import platform
from pathlib import Path
from datetime import datetime, timedelta
from urllib.parse import urlparse, parse_qs, urlunparse
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QFileDialog, QProgressBar, QMessageBox, QRadioButton,
    QButtonGroup, QScrollArea
)
from PyQt6.QtGui import QPixmap, QIcon
from PyQt6.QtCore import Qt, QRunnable, QThreadPool, QObject, pyqtSignal, pyqtSlot

# First make sure pytube is installed
try:
    from pytube import YouTube, Search
    from pytube.exceptions import PytubeError, RegexMatchError, VideoUnavailable
except ImportError:
    print("Error: pytube not installed. Please run: pip install pytube")
    sys.exit(1)

os_type = platform.system()

class Cache:
    def __init__(self, cache_file="yt_cache.json", expiration_time=timedelta(hours=1)):
        self.cache_file = Path(cache_file)
        self.expiration_time = expiration_time
        self.cache = self.load_cache()

    def load_cache(self):
        try:
            if self.cache_file.exists():
                with open(self.cache_file, 'r') as f:
                    return json.load(f)
            return {}
        except (json.JSONDecodeError, IOError) as e:
            print(f"Error loading cache: {e}")
            return {}

    def save_cache(self):
        try:
            with open(self.cache_file, 'w') as f:
                json.dump(self.cache, f, indent=2)
        except IOError as e:
            print(f"Error saving cache: {e}")

    def get(self, key):
        if key in self.cache:
            timestamp, value = self.cache[key]
            if datetime.now() - datetime.fromisoformat(timestamp) < self.expiration_time:
                return value
        return None

    def set(self, key, value):
        self.cache[key] = (datetime.now().isoformat(), value)
        self.save_cache()


class WorkerSignals(QObject):
    finished = pyqtSignal()
    error = pyqtSignal(str)
    result = pyqtSignal(object)
    progress = pyqtSignal(int)
    status = pyqtSignal(str)


class SearchWorker(QRunnable):
    def __init__(self, query, cache):
        super().__init__()
        self.query = query
        self.cache = cache
        self.signals = WorkerSignals()

    @pyqtSlot()
    def run(self):
        try:
            self.signals.status.emit("Processing input...")
            
            # First check if this is a YouTube URL
            if self.is_youtube_url(self.query):
                try:
                    # Try with pytube first
                    yt = YouTube(self.query)
                    try:
                        # Test if we can get basic info
                        title = yt.title
                        result_data = {
                            'title': title,
                            'url': yt.watch_url,
                            'thumbnail_url': yt.thumbnail_url,
                            'length': yt.length,
                            'author': yt.author
                        }
                        self.signals.result.emit(result_data)
                        self.signals.status.emit("Found video from URL")
                        self.signals.finished.emit()
                        return
                    except Exception as e:
                        # Fallback to manual extraction if pytube fails
                        video_id = self.extract_video_id(self.query)
                        if video_id:
                            result_data = {
                                'title': f"Video ({video_id})",
                                'url': f"https://www.youtube.com/watch?v={video_id}",
                                'thumbnail_url': f"https://img.youtube.com/vi/{video_id}/hqdefault.jpg",
                                'length': 0,
                                'author': "Unknown"
                            }
                            self.signals.result.emit(result_data)
                            self.signals.status.emit("Found video from URL (basic info)")
                            self.signals.finished.emit()
                            return
                        else:
                            raise PytubeError("Couldn't extract video ID from URL")
                except Exception as e:
                    self.signals.error.emit(f"URL processing error: {str(e)}")
                    return
            
            # Rest of the search implementation remains the same...
            self.signals.status.emit("Searching YouTube...")
            cached_results = self.cache.get(self.query)
            if cached_results:
                for result in cached_results:
                    self.signals.result.emit(result)
                self.signals.status.emit("Loaded from cache")
            else:
                search = Search(self.query)
                results = []
                
                for i, result in enumerate(search.results):
                    if i >= 10:
                        break
                    
                    try:
                        result_data = {
                            'title': result.title,
                            'url': result.watch_url,
                            'thumbnail_url': result.thumbnail_url,
                            'length': result.length,
                            'author': result.author
                        }
                        results.append(result_data)
                        self.signals.result.emit(result_data)
                    except Exception as e:
                        print(f"Error processing result {i}: {e}")
                
                if results:
                    self.cache.set(self.query, results)
                
                self.signals.status.emit(f"Found {len(results)} results")
            
            self.signals.finished.emit()
        except Exception as e:
            self.signals.error.emit(f"Search error: {str(e)}")

    def extract_video_id(self, url):
        """Extract video ID from URL when pytube fails"""
        try:
            parsed = urlparse(url)
            if 'youtu.be' in parsed.netloc:
                return parsed.path[1:]  # Remove leading slash
            elif 'youtube.com' in parsed.netloc:
                query = parse_qs(parsed.query)
                return query.get('v', [None])[0]
        except:
            return None

    def is_youtube_url(self, text):
        """Check if the input text is a YouTube URL"""
        if not text or not isinstance(text, str):
            return False
        if not text.startswith(('http://', 'https://')):
            return False
        return any(domain in text for domain in ['youtube.com', 'youtu.be'])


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
            self.signals.status.emit("Preparing download...")
            
            yt = YouTube(
                self.video_url,
                on_progress_callback=self.update_progress,
                on_complete_callback=self.on_complete
            )
            
            # Additional video info check
            try:
                title = yt.title
                self.signals.status.emit(f"Downloading: {title}")
            except VideoUnavailable:
                raise PytubeError("Video is unavailable or private")
            
            if self.audio_only:
                stream = yt.streams.filter(only_audio=True).order_by('abr').desc().first()
                if not stream:
                    raise PytubeError("No suitable audio stream found")
            else:
                stream = yt.streams.filter(
                    progressive=True,
                    file_extension='mp4'
                ).order_by('resolution').desc().first()
                if not stream:
                    raise PytubeError("No suitable video stream found")
            
            self.signals.progress.emit(0)
            
            # Create download directory if it doesn't exist
            Path(self.download_location).mkdir(parents=True, exist_ok=True)
            
            # Start download
            stream.download(output_path=self.download_location)
            
        except RegexMatchError:
            self.signals.error.emit("Invalid YouTube URL or video not found")
        except VideoUnavailable:
            self.signals.error.emit("Video is unavailable or private")
        except PytubeError as e:
            self.signals.error.emit(f"YouTube error: {str(e)}")
        except Exception as e:
            self.signals.error.emit(f"Unexpected error: {str(e)}")

    def update_progress(self, stream, chunk, bytes_remaining):
        total_size = stream.filesize
        if total_size:
            bytes_downloaded = total_size - bytes_remaining
            percentage = (bytes_downloaded / total_size) * 100
            self.signals.progress.emit(int(percentage))
            self.signals.status.emit(f"Downloading... {int(percentage)}%")

    def on_complete(self, stream, file_path):
        self.signals.status.emit("Download complete")
        self.signals.finished.emit()


class DownloadWorker(QRunnable):
    def __init__(self, video_url, audio_only, download_location):
        super().__init__()
        self.video_url = video_url
        self.audio_only = audio_only
        self.download_location = download_location
        self.signals = WorkerSignals()
        self.max_retries = 3
        self.user_agents = [
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:89.0) Gecko/20100101 Firefox/89.0",
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/14.0.3 Safari/605.1.15"
        ]

    @pyqtSlot()
    def run(self):
        try:
            self.signals.status.emit("Initializing download...")
            
            for attempt in range(self.max_retries + 1):
                try:
                    # Rotate user agents
                    current_agent = self.user_agents[attempt % len(self.user_agents)]
                    
                    # Initialize YouTube with custom headers
                    yt = YouTube(
                        self.video_url,
                        on_progress_callback=self.update_progress,
                        on_complete_callback=self.on_complete,
                        use_oauth=False,
                        allow_oauth_cache=True
                    )
                    
                    # Apply headers through the request handler
                    yt._author.headers['User-Agent'] = current_agent
                    yt._vid_info.headers['User-Agent'] = current_agent
                    
                    # Bypass age restriction if needed
                    try:
                        title = yt.title
                    except:
                        yt.bypass_age_gate()
                        title = yt.title
                    
                    self.signals.status.emit(f"Downloading: {title}")
                    
                    # Get stream with multiple fallback options
                    stream = self.get_stream_with_retry(yt)
                    if not stream:
                        raise PytubeError("No suitable stream found")
                    
                    # Prepare download directory
                    download_dir = Path(self.download_location)
                    download_dir.mkdir(parents=True, exist_ok=True)
                    
                    # Start download with timeout
                    self.signals.progress.emit(0)
                    stream.download(
                        output_path=str(download_dir),
                        filename=f"{self.sanitize_filename(title)}.{'mp3' if self.audio_only else 'mp4'}", 
                        timeout=10
                    )
                    
                    break  # Success - exit retry loop
                    
                except Exception as e:
                    if attempt >= self.max_retries:
                        raise  # Final attempt failed
                    
                    wait_time = 2 + attempt * 2  # Progressive backoff
                    self.signals.status.emit(f"Retrying with different approach (attempt {attempt + 1}/{self.max_retries})...")
                    import time
                    time.sleep(wait_time)
            
        except RegexMatchError:
            self.signals.error.emit("Invalid YouTube URL or video not found")
        except VideoUnavailable:
            self.signals.error.emit("Video is unavailable or private")
        except PytubeError as e:
            self.signals.error.emit(f"YouTube error: {str(e)}")
        except Exception as e:
            self.signals.error.emit(f"Download failed: {str(e)}")

    def get_stream_with_retry(self, yt):
        """Get stream with multiple fallback strategies"""
        try:
            if self.audio_only:
                # Try various audio stream options
                streams = yt.streams.filter(only_audio=True)
                return streams.order_by('abr').desc().first() or \
                       streams.filter(mime_type="audio/mp4").first()
            else:
                # Try progressive streams first
                stream = yt.streams.filter(
                    progressive=True,
                    file_extension='mp4'
                ).order_by('resolution').desc().first()
                
                if not stream:  # Fallback to DASH streams
                    video_stream = yt.streams.filter(
                        adaptive=True,
                        file_extension='mp4'
                    ).order_by('resolution').desc().first()
                    audio_stream = yt.streams.filter(
                        only_audio=True,
                        mime_type="audio/mp4"
                    ).order_by('abr').desc().first()
                    if video_stream:
                        return video_stream
                
                return stream
        except:
            return None

    def sanitize_filename(self, filename):
        """Remove invalid characters from filename"""
        import re
        return re.sub(r'[\\/*?:"<>|]', "", filename)

    def update_progress(self, stream, chunk, bytes_remaining):
        """Update download progress"""
        total_size = stream.filesize
        if total_size:
            percent = (1 - bytes_remaining / total_size) * 100
            self.signals.progress.emit(int(percent))
            self.signals.status.emit(f"Downloading... {int(percent)}%")

    def on_complete(self, stream, file_path):
        """Handle download completion"""
        self.signals.status.emit("Finalizing download...")
        
        # Convert to MP3 if audio only was selected
        if self.audio_only:
            try:
                import os
                base, ext = os.path.splitext(file_path)
                if ext.lower() != '.mp3':
                    mp3_path = f"{base}.mp3"
                    from pydub import AudioSegment
                    audio = AudioSegment.from_file(file_path)
                    audio.export(mp3_path, format="mp3")
                    os.remove(file_path)
                    file_path = mp3_path
            except ImportError:
                pass  # pydub not available
        
        self.signals.status.emit(f"Download complete: {file_path}")
        self.signals.finished.emit()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("YouTube Downloader")
        self.resize(800, 600)
        
        try:
            self.setWindowIcon(QIcon("youtube_icon.png"))
        except:
            pass

        self.cache = Cache()
        self.threadpool = QThreadPool()
        self.selected_video = None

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
        self.video_radio = QRadioButton("Video (MP4)")
        self.video_radio.setChecked(True)
        self.radio_group = QButtonGroup()
        self.radio_group.addButton(self.audio_radio)
        self.radio_group.addButton(self.video_radio)

        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setTextVisible(True)

        self.status = QLabel("Status: Ready")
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

    def clean_youtube_url(self, url):
        """Clean and standardize YouTube URLs"""
        if not url:
            return None
            
        # Ensure it starts with http/https
        if not url.startswith(('http://', 'https://')):
            url = 'https://' + url
            
        try:
            parsed = urlparse(url)
            
            # Handle youtu.be short links
            if 'youtu.be' in parsed.netloc:
                video_id = parsed.path[1:]  # Remove leading slash
                if not video_id:
                    return None
                return f'https://www.youtube.com/watch?v={video_id}'
                
            # Handle regular YouTube URLs
            elif 'youtube.com' in parsed.netloc:
                query = parse_qs(parsed.query)
                if 'v' in query:
                    video_id = query['v'][0]
                    # Rebuild URL with just the essential parameters
                    return f'https://www.youtube.com/watch?v={video_id}'
            
            return None
        except:
            return None

    def check_input(self):
        """Check if input is valid for downloading"""
        text = self.input.text().strip()
        
        # Enable download button if:
        # 1. We have a selected video from search results, OR
        # 2. The input is a valid YouTube URL
        is_valid_url = bool(self.clean_youtube_url(text))
        self.download_button.setEnabled(self.selected_video is not None or is_valid_url)

    def start_search(self):
        query = self.input.text().strip()
        if not query:
            self.status.setText("Status: Please enter a search term.")
            return
            
        # Clear previous results
        self.clear_results()
                
        self.status.setText("Status: Processing...")
        self.download_button.setEnabled(False)
        self.selected_video = None

        worker = SearchWorker(query, self.cache)
        worker.signals.result.connect(self.display_result)
        worker.signals.error.connect(self.show_error)
        worker.signals.status.connect(self.status.setText)
        worker.signals.finished.connect(lambda: self.check_input())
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
            
            # Thumbnail
            thumbnail_label = QLabel()
            thumbnail_label.setFixedSize(120, 90)
            thumbnail_label.setStyleSheet("background-color: #000;")
            
            # Load thumbnail in background
            def load_thumbnail():
                try:
                    response = requests.get(result_data['thumbnail_url'], timeout=5)
                    if response.status_code == 200:
                        pixmap = QPixmap()
                        pixmap.loadFromData(response.content)
                        thumbnail_label.setPixmap(
                            pixmap.scaled(120, 90, 
                                        Qt.AspectRatioMode.KeepAspectRatio,
                                        Qt.TransformationMode.SmoothTransformation)
                        )
                except Exception as e:
                    print(f"Error loading thumbnail: {e}")
            
            QThreadPool.globalInstance().start(load_thumbnail)
            
            # Video info
            info_widget = QWidget()
            info_layout = QVBoxLayout()
            info_layout.setContentsMargins(5, 0, 0, 0)
            
            title_label = QLabel(f"<b>{result_data['title']}</b>")
            title_label.setWordWrap(True)
            
            author_label = QLabel(f"Channel: {result_data.get('author', 'Unknown')}")
            duration = result_data['length']
            duration_label = QLabel(f"Duration: {duration//60}:{duration%60:02d}")
            
            info_layout.addWidget(title_label)
            info_layout.addWidget(author_label)
            info_layout.addWidget(duration_label)
            info_widget.setLayout(info_layout)
            
            layout.addWidget(thumbnail_label)
            layout.addWidget(info_widget, stretch=1)
            result_widget.setLayout(layout)
            
            # Make clickable
            result_widget.mousePressEvent = lambda e: self.select_video(result_data)
            self.results_area.addWidget(result_widget)
            
        except Exception as e:
            print(f"Error displaying result: {e}")

    def select_video(self, video_data):
        """Handle when a video is selected from search results"""
        self.selected_video = video_data
        clean_url = self.clean_youtube_url(video_data['url'])
        if clean_url:
            self.input.setText(clean_url)
            self.download_button.setEnabled(True)
            self.status.setText(f"Status: Selected: {video_data['title']}")
        else:
            self.show_error("Invalid video URL")

    def start_download(self):
        if not self.download_button.isEnabled():
            return
            
        # Get the URL to download
        url = (self.selected_video['url'] if self.selected_video 
               else self.input.text().strip())
        
        # Clean and validate the URL
        clean_url = self.clean_youtube_url(url)
        if not clean_url:
            self.show_error("Invalid YouTube URL")
            return
            
        # Prepare for download
        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.status.setText("Status: Starting download...")
        self.download_button.setEnabled(False)
        
        # Get download location
        download_dir = str(Path.home() / "Downloads")
        audio_only = self.audio_radio.isChecked()
        
        # Start download worker
        worker = DownloadWorker(clean_url, audio_only, download_dir)
        worker.signals.progress.connect(self.update_progress)
        worker.signals.finished.connect(self.download_complete)
        worker.signals.error.connect(self.show_error)
        worker.signals.status.connect(self.status.setText)
        self.threadpool.start(worker)

    def update_progress(self, percent):
        self.progress_bar.setValue(percent)

    def download_complete(self):
        self.progress_bar.setVisible(False)
        self.download_button.setEnabled(True)
        QMessageBox.information(self, "Success", "Download completed successfully!")
        self.status.setText("Status: Download complete!")

    def show_error(self, message):
        self.progress_bar.setVisible(False)
        self.download_button.setEnabled(True)
        self.status.setText(f"Status: Error - {message}")
        QMessageBox.critical(self, "Error", message)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    
    # Set up pytube with the latest cipher
    try:
        from pytube import cipher
        cipher.Cipher.get_initial_function_name = lambda self: 'DE'
    except:
        pass
    
    window = MainWindow()
    window.show()
    sys.exit(app.exec())