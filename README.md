# QuickVideoCut

最快的视频无损剪切工具。预览、打标记、一键无损导出。

![Python](https://img.shields.io/badge/python-3.9+-blue)
![PyQt6](https://img.shields.io/badge/Qt-PyQt6-green)
![FFmpeg](https://img.shields.io/badge/编码-FFmpeg%20流复制-orange)

![img](./image/2026-05-05_223552.png)
## 功能

- 视频播放（mpv 内核，硬件加速解码）
- Mark In / Mark Out 标记片段起止点
- 支持多片段批量标记
- 一键无损导出：`ffmpeg -c copy`，不重新编码，速度极快
- 播放速度调节（0.5x – 2x）
- 键盘快捷键：← → 快进快退 10 秒，空格播放/暂停

## 环境要求

- Python 3.9+
- FFmpeg（系统 PATH 中可用）
- libmpv-2.dll（放在项目根目录或 PATH 中）

## 快速开始

```bash
# 创建虚拟环境
python -m venv venv
venv\Scripts\pip install -r requirements.txt   # Windows
# venv/bin/pip install -r requirements.txt      # macOS / Linux

# 获取 libmpv-2.dll
# Windows: 从 https://github.com/shinchiro/mpv-winbuild-cmake/releases
#          下载 mpv-dev-x86_64-*.7z，解压 libmpv-2.dll 到项目根目录
# macOS:   brew install mpv
# Linux:   sudo apt install libmpv-dev

# 启动
venv\Scripts\python main.py
```

## 使用方法

1. **Open** — 打开视频文件，自动开始播放
2. **Mark In** / **Mark Out** — 在当前播放位置标记起始/结束点
3. **Add Segment** — 将当前 In/Out 配对加入片段列表
4. 重复以上操作标记更多片段
5. **Export All** — 选择输出目录，一键导出所有片段为 `原文件名_seg1.mp4`、`_seg2.mp4` ...

导出使用 FFmpeg 流复制（`-c copy`），速度快且完全无损。

### 键盘快捷键

| 按键 | 功能 |
|------|------|
| ← | 后退 10 秒 |
| → | 前进 10 秒 |
| 空格 | 播放 / 暂停 |

### 视频右键菜单

在视频画面上右键选择播放速度：0.5x、0.75x、1x、1.25x、1.5x、2x。

## 项目结构

```
QuickVideoCut/
├── main.py              # 入口
├── main_window.py       # UI 布局与交互逻辑
├── video_player.py      # mpv 播放器封装
├── cutter.py            # FFmpeg 调用封装
├── requirements.txt     # Python 依赖
├── libmpv-2.dll         # mpv 运行时（需自行下载，不入仓库）
└── README.md
```
