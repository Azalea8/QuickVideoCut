# QuickVideoCut

Fast, lossless video cutter. Preview, mark segments, export with zero re-encoding.

![Python](https://img.shields.io/badge/python-3.9+-blue)
![PyQt6](https://img.shields.io/badge/Qt-PyQt6-green)
![FFmpeg](https://img.shields.io/badge/encoding-FFmpeg%20stream%20copy-orange)

![img](./image/2026-05-05_223552.png)
## Features

- Play video (mpv-backed, hardware-accelerated decoding)
- Mark In / Mark Out to define segments
- Multiple segments in one session
- Export all segments at once via `ffmpeg -c copy` (lossless, no re-encode)
- Speed control (0.5x – 2x)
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

1. **Open File** — select a video, starts playing immediately
2. **Mark In** / **Mark Out** — mark the current position as start or end
3. **Add Segment** — save the In/Out pair to the segment list
4. Repeat for more segments
5. **Export All** — choose output folder, all segments exported as `*_seg1.mp4`, `*_seg2.mp4`, ...

Export uses FFmpeg stream copy (`-c copy`), so it's fast and lossless.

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
├── main_window.py       # UI layout and interaction logic
├── video_player.py      # mpv player wrapper
├── cutter.py            # FFmpeg subprocess wrapper
├── requirements.txt     # Python dependencies
├── libmpv-2.dll         # mpv runtime (not in repo, download separately)
└── README.md
```
