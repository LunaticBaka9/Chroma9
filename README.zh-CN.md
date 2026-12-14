<p align="center">
  <img src="./assets/lofi_studio_icon.png" alt="Chroma9 图标" width="128" />
</p>

<h1 align="center">Chroma9</h1>

<p align="center">
  <strong>跨平台 Neo-Retro / Lo-Fi 影像调色与复古压制工具箱</strong>
</p>

<p align="center">
  <a href="./README.md">English</a> | <strong>简体中文</strong>
</p>

---

## 一、基础功能与兼容平台

**Chroma9** 将视频 Lo-Fi 后期压制、静态图片复古胶片仿真、复古播放质感模拟以及自定义画面叠字整合到一个支持实时对比预览的跨平台工作流中，覆盖 **Linux**、**Windows** 与 **Android** 三端。

### 兼容平台一览

| 平台 | 技术栈 | 发布形态 | 环境要求 |
| :--- | :--- | :--- | :--- |
| **Linux (x86_64)** | Python + PySide6 + FFmpeg | `Chroma9-x86_64.AppImage` / 源码运行 | Wayland（KDE Plasma 6 等）或 X11 |
| **Windows (x86_64)** | Python + PySide6 + FFmpeg | `Chroma9.exe`（单文件）/ `Chroma9-windows-onedir.zip`（目录版）/ 源码运行 | Windows 10 / 11（64 位） |
| **Android** | Kotlin + Jetpack Compose + MediaCodec/MediaMuxer | `Chroma9.apk` / `Chroma9-debug.apk`（`com.lunaticbaka.chroma9`） | Android 8.0+（API 26+），支持 `arm64-v8a` / `armeabi-v7a` / `x86` / `x86_64` |

### 核心功能特性

- **实时多模式对比预览**：
  - 支持双屏并排、像素级对齐的滑动分屏对比，以及一键**基准直出对照**（临时旁路调色/特效核对原片，期间所有预设/滑块/标签仍可自由操作）。
  - Android 端支持双指缩放、平移及点击放大全屏预览；桌面端支持视频时间轴实时抽帧预览与 3 秒片段试看。
- **多素材独立参数工作流**：
  - 支持批量多选导入图片与视频至顶部素材切换条，每条素材独立保存专属调色、复古特效与文字参数，带已调/已导状态标记，支持单条重置、一键铺底到全部，以及单独导出 / 后台批量队列导出。
- **内置 Neo-Retro 风格预设**：
  - 内置 **王家卫港风**（`14 fps` 抽帧 + `tmix` 4 帧加权残像 → `24 fps` 输出、暗部偏青/高光霓虹暖红、柔光与暗角）、**VLC 老片回放**（双线性降分回弹与边缘柔化）、**日系清冷**、**深夜散步 DV**、**黄昏暖调**、**低分复古** 与 **原片重置**；桌面端额外支持 JSON 预设导入导出与完整 FFmpeg 命令行实时复制。
- **精细化影调、老镜头质感与复古视效**：
  - **影调与色彩**：亮度、对比度、伽马、暗部黑位抬升、高光柔和压缩、饱和度、暗部/高光冷暖分离、绿色偏青、全局色相；所有滑块均支持点击数字手动输入并自动边界钳制。
  - **低分与老镜头光学**：降采样缩放回弹宽度、高光柔光光晕（阈值 / Sigma / 透明度）、水平/垂直镜头色散紫边、动态胶片颗粒与四角暗角。
  - **动态抽帧与复古播放**：王家卫 Step-Print 抽帧与 `tmix` 残像权重、VLC 怀旧回放柔化、CRT 扫描线、左右边缘暖橙红漏光、VHS 磁带底边扰动与边缘软化、右下角琥珀橙复古日期戳。
  - **自定义自由文字层**：内置一键快捷填字模板（`片名角标`、`深夜记录`、`播放提示 PLAY ▶`、`状态标尺`），输入或改位/改色自动启用，统一 `4.5%~5%` 安全边距、中英文无乱码显示，并可折叠微调 XY 偏移、描边、投影与生效时间段。
- **独立运行时与原生媒体流**：
  - **桌面端**：`ffmpeg_manager.py` 按 `LOFI_FFMPEG_BIN` → 本地 `bin/` → 首次联网自动拉取静态 FFmpeg 到 `bin/` → 系统 `PATH` 兜底顺序自动解析，并完成核心滤镜与编码器自检（`drawtext` / `geq` / `tmix` / `curves` / `gblur` / `libx264`）；内置 ADB 相机拉取与批量队列。
  - **Android 端**：原生 SAF / Photo Picker 多选导入，后台渲染先写缓存再通过 `MediaStore` 发布到相册（`Pictures/LoFiStudio`、`Movies/LoFiStudio`），导出命名统一为 `{原名}_lofi.{后缀}`，支持 H.264 视频编码 + AAC 音轨无损透传及固定 V1+V2+V3 签名无缝覆盖升级。

---

## 二、安装方法

请前往 [GitHub Releases](https://github.com/LunaticBaka9/Chroma9/releases) 下载对应平台的预编译安装包。

### Windows（64 位）

提供两种便携包形态，无需安装 Python 环境：
- **单文件版（`Chroma9.exe`）**：下载后直接双击运行。
- **目录版（`Chroma9-windows-onedir.zip`，启动速度更快）**：解压后运行 `Chroma9\Chroma9.exe`。

> **关于 FFmpeg**：程序同级目录若无 `bin\ffmpeg.exe`，首次启动会自动在后台拉取静态 GPL 版 FFmpeg 到 `bin\` 目录（期间若有系统 `PATH` 中的 `ffmpeg` 会先临时兜底；也可通过环境变量 `LOFI_FFMPEG_BIN` 手动指定路径）。

### Linux（`x86_64`）

下载 `Chroma9-x86_64.AppImage`，赋予可执行权限后直接启动：

```bash
chmod +x Chroma9-x86_64.AppImage
./Chroma9-x86_64.AppImage
```

> 如果当前系统未安装 FUSE（如部分容器或精简发行版），可使用免挂载模式启动：
> ```bash
> APPIMAGE_EXTRACT_AND_RUN=1 ./Chroma9-x86_64.AppImage
> ```
> 与 Windows 相同，首次运行若同级目录无 `bin/ffmpeg`，会自动按需拉取静态 FFmpeg 到同级 `bin/` 目录或回退使用系统 `ffmpeg`。

### Android（Android 8.0+ / API 26+）

- **手机直接安装**：下载 Release 中的 **`Chroma9.apk`**（推荐日常使用，体积约 11 MB）或 `Chroma9-debug.apk`，在手机文件管理器中点击安装（首次安装允许未知来源即可）。
- **通过 ADB 安装**：
  ```bash
  adb install -r Chroma9.apk
  ```
- **Linux Droidloom 容器安装与启动**：
  ```bash
  droidloomctl install Chroma9-debug.apk
  droidloomctl launch com.lunaticbaka.chroma9
  ```

---

## 三、从源码构建

### 获取源码

```bash
git clone https://github.com/LunaticBaka9/Chroma9.git
cd Chroma9
```

### 桌面端（Linux / Windows）

#### 直接源码运行

需要 **Python 3.10+** 与 **PySide6**：

```bash
pip install PySide6
python3 main.py
```

Linux 下也可直接运行 `./run.sh`。首次启动会自动拉取 FFmpeg 到 `bin/`（或使用系统已安装的 `ffmpeg`）。

#### 构建 Linux AppImage

需要 `PySide6`、`Pillow`、`pyinstaller` 与 `mksquashfs`（缺少 `appimagetool` 时脚本会自动下载到 `tools/`）：

```bash
uv venv .venv-build
uv pip install --python .venv-build/bin/python PySide6 Pillow pyinstaller

# 轻量模式（运行时按需自动拉取 FFmpeg）
.venv-build/bin/python build_package.py --target appimage --mode light --out dist

# 内嵌模式（将本地 bin/ffmpeg 与 bin/ffprobe 一起打入包内离线即用）
.venv-build/bin/python build_package.py --target appimage --mode embedded --out dist
```

构建产物：`dist/Chroma9-x86_64.AppImage`。

#### 构建 Windows `.exe`（目录版与单文件版）

在 Windows 10/11 本机或虚拟机中：
- **一键脚本**：运行 `build_win10.bat`（同目录放有 `uv.exe` 时自动免安装引导 Python 3.11 环境，否则使用系统 Python 3，自动打包目录版与单文件版）。
- **手动命令行打包**：
  ```bat
  pip install PySide6 Pillow pyinstaller
  python build_package.py --target windows-onedir --mode light --out dist
  python build_package.py --target windows-onefile --mode light --out dist
  ```

构建产物：`dist\Chroma9\Chroma9.exe`（目录版）与 `dist\Chroma9.exe`（单文件版）。

### Android 端（`android/`）

需要 **JDK 17+ / 21** 与 **Android SDK（API 35、Build-Tools 35.0.0）**。

1. **配置 SDK 路径**：新建 `android/local.properties`：
   ```properties
   sdk.dir=/path/to/Android/Sdk
   ```
2. **（可选）配置固定本地签名证书**：将 `android/keystore.properties.example` 复制为 `android/keystore.properties`（已被 `.gitignore` 忽略）并填写本地 `.jks` 路径与密码，即可让 `debug` 与 `release` 统一使用固定 V1+V2+V3 签名实现跨环境覆盖升级：
   ```properties
   storeFile=keystore/lofi-studio.jks
   storePassword=YOUR_PASSWORD
   keyAlias=lofi-studio
   keyPassword=YOUR_PASSWORD
   ```
3. **编译 APK**：
   ```bash
   cd android
   ./gradlew assembleDebug assembleRelease
   ```
   构建产物：
   - `android/app/build/outputs/apk/debug/Chroma9-debug.apk`
   - `android/app/build/outputs/apk/release/Chroma9.apk`
4. **一键编译并部署至 Droidloom**：
   ```bash
   ./android/build_and_deploy_droidloom.sh
   ```
5. **运行设备端视频导出 E2E 集成测试**：
   ```bash
   cd android
   ./gradlew connectedDebugAndroidTest
   ```
