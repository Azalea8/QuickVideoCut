# QuickVideoCut

最快的视频无损剪切工具。预览、打标记、一键无损导出。

![Python](https://img.shields.io/badge/python-3.9+-blue)
![PyQt6](https://img.shields.io/badge/Qt-PyQt6-green)
![FFmpeg](https://img.shields.io/badge/编码-FFmpeg%20流复制-orange)

![img](./image/2026-05-05_223552.png)
## 功能

- **多视频批量处理**：一次性导入多条视频，左侧边栏管理
- 视频播放（mpv 内核，硬件加速解码、选中自动播放）
- Mark In（橙色）/ Mark Out（紫色）— 标记即自动形成片段，进度条同步显示竖线
- 每条视频独立管理多片段，剪切过的视频高亮标记
- 一键批量导出：所有已剪切视频统一导出，每条视频输出到独立子文件夹
- FFmpeg 流复制（`-c copy`），无损不重新编码，速度极快
- 播放速度调节（0.5x – 2x）
- 可拖拽收放的侧边栏
- 日志记录器（五级可调，输出到文件）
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

1. **+ Add / Add Video** — 导入一条或多条视频，第一条自动播放
2. 点击左侧列表切换视频，每条视频独立管理片段
3. **Mark In**（橙色）— 标记起始点，进度条显示橙色竖线
4. **Mark Out**（紫色）— 标记结束点，自动形成片段
5. 重复以上操作为不同视频标记更多片段
6. **Remove** — 选中片段后删除
7. **Export All** — 选择输出根目录，每个已剪切视频导出到独立子文件夹
8. **Settings** — 调整日志级别

导出使用 FFmpeg 流复制（`-c copy`），速度快且完全无损。
- 左侧边栏可拖拽收放，剪切过的视频会高亮显示（橙色右边栏 + 微紫背景）

## 核心思路

### 流复制（Stream Copy）—— 快且无损

视频由三种帧组成：**I 帧**（完整画面）、P 帧和 B 帧（只存差异数据）。解码必须从 I 帧开始，因为 P/B 帧依赖前面的帧数据。

常规剪切工具会**重新编码**整个视频——慢且每次编码损失画质。QuickVideoCut 使用 FFmpeg 的 `-c copy`（流复制），直接复制原始数据流，不经过解码→编码过程：

| 方式 | 速度 | 画质 | 精度 |
|------|------|------|------|
| 重编码 | 慢（分钟级） | 每次有损 | 帧精确 |
| 流复制 | 极快（秒级） | 完全无损 | 关键帧对齐 |

**代价**：流复制模式下，实际剪切起点会落在离你选中位置**最近的上一个 I 帧**，通常偏差 2-5 秒（取决于视频的 GOP 大小）。对于快速粗剪来说这完全可接受。

### 帧精确预览 —— `hr_seek`

虽然导出按关键帧对齐，但**预览是帧精确的**。mpv 播放器设置 `hr_seek=yes`，每次 seek 时自动从上一个关键帧静默解码到目标帧：

```
你拖到 00:05 →
  mpv 找到上一个 I 帧 00:03 →
    从 00:03 开始解码，丢弃 00:03-00:05 的帧 →
      显示 00:05 的精确画面
```

这个"偷偷解码"的过程对用户透明，毫秒级完成，拖进度条无感知延迟。

### 硬件加速解码

mpv 配置 `hwdec=auto`，视频解码全部走 GPU 硬解（DXVA2/NVDEC/VAAPI），CPU 占用极低。4K 视频拖拽预览流畅无卡顿。

### 毫秒精度时间戳

内部所有时间以毫秒整数存储和计算（MP4/WebM 的 `mvhd`/` SegmentBase` 天然支持毫秒精度），显示格式 `MM:SS.mmm`。标记、片段列表、进度条均同步到毫秒。

### 单播放器复用 + 缩略图无阻碍

- 只实例化一个 mpv 播放器，切换视频时复用，旧视频自动释放内存
- 侧边栏无缩略图提取——零子进程开销，导入几十条视频 UI 始终流畅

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
├── main_window.py       # UI 布局与交互逻辑（多视频管理）
├── video_player.py      # mpv 播放器封装
├── cutter.py            # FFmpeg 调用封装
├── logger.py            # 日志记录器（五级可调）
├── QuickVideoCut.spec   # PyInstaller 打包配置
├── requirements.txt     # Python 依赖
├── libmpv-2.dll         # mpv 运行时（需自行下载，不入仓库）
└── README.md
```
