# YouTube Downloader (Linux)

A PyQt6 app for saving videos you own or have permission to download. You can search or paste a video link. Video mode picks the best available resolution and frame rate and merges video and audio without re-encoding; the container is selected to fit the streams. Audio mode converts to MP3.

## Run

Install Python 3.10+, FFmpeg (including ffprobe), and a JavaScript runtime supported by yt-dlp (Deno recommended; a supported Node version also works). Then:

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -U -r requirements.txt
python main.py
```

Paste a video URL and click **Download**. Files are saved in Downloads. The same backend is available without a GUI:

```bash
python downloader.py 'https://www.youtube.com/watch?v=VIDEO_ID' --output ~/Downloads
```

If YouTube changes playback, update `yt-dlp[default]` in the virtual environment. This tool does not ask for browser cookies or try to bypass sign-in or access restrictions.

## Test and package

```bash
python -m unittest discover -s tests -v
python -m pip install pyinstaller
pyinstaller --onefile --windowed --collect-all yt_dlp --name yt-downloader main.py
```

FFmpeg and the JavaScript runtime are still system dependencies of the packaged application.

License: MIT.
