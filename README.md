# Lo-Fi Studio

Neo-Retro / Lo-Fi 影像与调色工具箱，包含 **Linux 桌面端（Python + PySide6 + FFmpeg）** 与 **Android 原生端 MVP（Kotlin + Jetpack Compose）**。

## 目录结构

- 桌面端（根目录）：
  - `main.py`：PySide6 深色独立主题主界面、双屏/滑块分屏对比、多素材独立参数工作流、点击数值输入、单条/批量导出与 ADB 拉取队列
  - `engine.py`：FFmpeg 动态滤镜链构建（影调曲线、冷暖分离、降采样回弹、Bloom 柔光、色散紫边、胶片颗粒、王家卫抽帧 `tmix`、VLC 老片回放、CRT 扫描线、边缘漏光、VHS 磁带底边扰动、自由文字层、日期戳）
  - `presets.py`：内置风格模板与 JSON 预设导入导出
  - `ffmpeg_manager.py`：独立 `ffmpeg` / `ffprobe` 解析、能力自检与自动拉取缓存封装（`LOFI_FFMPEG_BIN` → `bin/` → 自动拉取 → 系统 `PATH` 兜底）
  - `adb_tools.py`：ADB 设备检测与相机目录拉取
  - `build_package.py` / `run.sh`：打包与启动脚本
- Android 原生端（`android/`）：
  - Kotlin + Jetpack Compose 竖屏/横屏自适应界面、顶部多素材独立参数切换条、分屏/双屏/基准直出预览（双指缩放平移）
  - 原生 `LoFiBitmapEngine` 像素 LUT/Canvas 滤镜管线 + `VideoExportEngine`（`MediaCodec` H.264 + `MediaMuxer` + Step-Print `tmix`）
  - 原生 SAF / Photo Picker 导入与 `cacheDir` → `MediaStore` 相册导出
  - `android/build_and_deploy_droidloom.sh`：Gradle 编译并一键通过 `droidloomctl` 安装与启动验证
- 资源目录：`assets/lofi_studio_icon.png`

## 快速运行

- 桌面端：`./run.sh` 或 `python3 main.py`
- Android 端：`./android/build_and_deploy_droidloom.sh`（或使用 Android Studio 打开 `android/` 目录）
