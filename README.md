# YouTube Downloader (Linux)

A PyQt6-based YouTube downloader for Linux systems using `pytube`.

---

## 📁 Project Structure
```
youtube-downloader/
├── main.py
├── requirements.txt
├── README.md
└── dist/ (generated after packaging)
```

---

## 🧰 Requirements
- Python 3.10+
- PyQt6
- pytube
- PyInstaller <!-- (for packaging) -->

---

## 🐍 Create a Virtual Environment
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```
Install dependencies:
```bash
pip install -r requirements.txt
```

---

## ▶️ Run the Application
```bash
python main.py
```

---

## 🛠️ Package into Executable (Linux)

### ✅ Install PyInstaller
```bash
pip install pyinstaller
```

### ✅ 2. Package the App
Run this in the project root (where `main.py` is):
```bash
pyinstaller --onefile --noconsole --name yt-downloader main.py
```
- `--onefile`: Bundle everything into a single executable
- `--noconsole`: Hide terminal (for GUI apps)
- `--name`: Sets output name

### ✅ 3. Find Your Executable
It will be inside the `dist/` folder:
```bash
dist/yt-downloader
```

### ✅ 4. Run the App
```bash
./dist/yt-downloader
```

### 📝 Optional: Create a `.desktop` Launcher
Create `youtube-downloader.desktop`:
```ini
[Desktop Entry]
Name=YouTube Downloader
Exec=/full/path/to/dist/yt-downloader
Icon=utilities-terminal
Type=Application
Categories=Network;Video;
```
Make it executable:
```bash
chmod +x youtube-downloader.desktop
```

---

## 📄 License
MIT


## 🛠️ Package into Executable (Linux)

### ✅ 1. Install PyInstaller
```bash
pip install pyinstaller
```

### ✅ 2. Package the App
Run this in the project root (where `main.py` is):
```bash
pyinstaller --onefile --noconsole --name yt-downloader main.py
```
- `--onefile`: Bundle everything into a single executable
- `--noconsole`: Hide terminal (for GUI apps)
- `--name`: Sets output name

### ✅ 3. Find Your Executable
It will be inside the `dist/` folder:
```bash
dist/yt-downloader
```

### ✅ 4. Run the App
```bash
./dist/yt-downloader
```

### 📝 Optional: Create a `.desktop` Launcher
Create `youtube-downloader.desktop`:
```ini
[Desktop Entry]
Name=YouTube Downloader
Exec=/full/path/to/dist/yt-downloader
Icon=utilities-terminal
Type=Application
Categories=Network;Video;
```
Make it executable:
```bash
chmod +x youtube-downloader.desktop
```

---

## 📄 License
MIT
