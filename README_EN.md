# QuickVideoCut

Fast, lossless video cutter. Preview, mark segments, export with zero re-encoding.

![Python](https://img.shields.io/badge/python-3.9+-blue)
![PyQt6](https://img.shields.io/badge/Qt-PyQt6-green)
![FFmpeg](https://img.shields.io/badge/encoding-FFmpeg%20stream%20copy-orange)

![img](./image/2026-05-05_223552.png)
## Features

- **Multi-video batch processing**: import multiple videos at once, managed in a left sidebar
- Video playback (mpv-backed, hardware-accelerated decoding, auto-play on selection)
- Mark In (orange) / Mark Out (purple) — segments form instantly, with matching colored lines on seek bar
- Each video manages its own segments independently; cut videos are highlighted
- One-click batch export: all videos with segments are exported, each to its own subfolder
- FFmpeg stream copy (`-c copy`), lossless and extremely fast
- Speed control (0.5x – 2x)
- Resizable/collapsible sidebar
- Built-in logger (5 levels, writes to file)
- Settings menu for log level
- Keyboard shortcuts: ← → seek ±10s, Space play/pause

## Requirements

- Python 3.9+
- FFmpeg (in PATH)
- libmpv-2.dll (in project root or PATH)

## Quick Start

```bash
# Create virtual environment
python -m venv venv
venv\Scripts\pip install -r requirements.txt   # Windows
# venv/bin/pip install -r requirements.txt      # macOS / Linux

# Get libmpv-2.dll
# Windows: download from https://github.com/shinchiro/mpv-winbuild-cmake/releases
#          (mpv-dev-x86_64-*.7z), extract libmpv-2.dll to project root
# macOS:   brew install mpv
# Linux:   sudo apt install libmpv-dev

# Run
venv\Scripts\python main.py
```

## Usage

1. **+ Add / Add Video** — import one or more videos; the first starts playing automatically
2. Click a video in the left sidebar to switch; each video has its own segments
3. **Mark In** (orange) — mark start point; orange line appears on seek bar
4. **Mark Out** (purple) — mark end point; segment forms automatically
5. Repeat for different videos
6. **Remove** — delete selected segment
7. **Export All** — choose a root output folder; each cut video is exported to its own subfolder
8. **Settings** — adjust log level

Export uses FFmpeg stream copy (`-c copy`), so it's fast and lossless.
- The left sidebar is resizable and collapsible; cut videos are highlighted (purple left bar + tinted background)

### Keyboard shortcuts

| Key | Action |
|-----|--------|
| ← | Seek back 10s |
| → | Seek forward 10s |
| Space | Play / Pause |

### Right-click on video

Select playback speed: 0.5x, 0.75x, 1x, 1.25x, 1.5x, 2x.

## Project structure

```
QuickVideoCut/
├── main.py              # Entry point
├── main_window.py       # UI layout and interaction logic (multi-video)
├── video_player.py      # mpv player wrapper
├── cutter.py            # FFmpeg subprocess wrapper
├── logger.py            # Logger (5 levels, file output)
├── QuickVideoCut.spec   # PyInstaller packaging config
├── requirements.txt     # Python dependencies
├── libmpv-2.dll         # mpv runtime (not in repo, download separately)
└── README.md
```
