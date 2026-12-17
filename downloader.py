"""Shared backend for the desktop app and command line."""
import argparse
import re
import shutil
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from yt_dlp import YoutubeDL

VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")
HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"}


def canonical_url(value):
    value = value.strip()
    try:
        parsed = urlsplit(value if "://" in value else "https://" + value)
        if (parsed.scheme not in {"https", "http"} or parsed.hostname not in HOSTS
                or parsed.username is not None or parsed.port is not None):
            return None
    except ValueError:
        return None
    parts = parsed.path.strip("/").split("/")
    if parsed.hostname == "youtu.be":
        video_id = parts[0] if len(parts) == 1 else ""
    elif parsed.path == "/watch":
        video_id = parse_qs(parsed.query).get("v", [""])[0]
    elif len(parts) == 2 and parts[0] in {"shorts", "live", "embed"}:
        video_id = parts[1]
    else:
        return None
    if VIDEO_ID.fullmatch(video_id):
        return f"https://www.youtube.com/watch?v={video_id}"
    return None


def options():
    opts = {"quiet": True, "noplaylist": True, "socket_timeout": 20}
    if shutil.which("node") and not shutil.which("deno"):
        opts["js_runtimes"] = {"node": {}}
    return opts


def lookup(query):
    url = canonical_url(query)
    with YoutubeDL({**options(), "extract_flat": "in_playlist"}) as client:
        data = client.extract_info(url or f"ytsearch10:{query}", download=False)
    results = []
    for item in data.get("entries", [data]):
        if not item or not VIDEO_ID.fullmatch(item.get("id", "")):
            continue
        results.append({"title": item.get("title") or item["id"],
                        "url": "https://www.youtube.com/watch?v=" + item["id"],
                        "author": item.get("channel") or item.get("uploader") or "Unknown",
                        "length": int(item.get("duration") or 0)})
    return results


def download(url, destination, *, audio_only=False, progress=None):
    url = canonical_url(url)
    if not url:
        raise ValueError("Enter a valid YouTube video URL.")
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise RuntimeError("Install FFmpeg (including ffprobe) before downloading.")
    destination = Path(destination).expanduser().resolve()
    destination.mkdir(parents=True, exist_ok=True)
    saved = []

    def finished(filename):
        saved.append(Path(filename))

    opts = {
        **options(), "format": "bestaudio/best" if audio_only else "bestvideo*+bestaudio/best",
        "format_sort": ["res", "fps", "vcodec", "acodec"],
        "outtmpl": {"default": str(destination / "%(title).140B [%(id)s].%(ext)s")},
        "progress_hooks": [progress] if progress else [],
        "post_hooks": [finished],
        "overwrites": False,
    }
    if audio_only:
        opts["postprocessors"] = [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3"}]
    with YoutubeDL(opts) as client:
        client.extract_info(url, download=True)
    if not saved or not saved[-1].is_file():
        raise RuntimeError("The downloader did not produce a finished file.")
    return saved[-1]


def main():
    parser = argparse.ArgumentParser(description="Save an authorized YouTube video or audio.")
    parser.add_argument("url")
    parser.add_argument("--output", type=Path, default=Path.home() / "Downloads")
    parser.add_argument("--audio", action="store_true", help="Convert audio to MP3.")
    args = parser.parse_args()
    try:
        print(download(args.url, args.output, audio_only=args.audio))
    except Exception as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
