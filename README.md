<p align="center">
  <img src="./assets/lofi_studio_icon.png" alt="Chroma9 Icon" width="128" />
</p>

<h1 align="center">Chroma9</h1>

<p align="center">
  <strong>Cross-Platform Neo-Retro / Lo-Fi Video &amp; Photo Color Grading Studio</strong>
</p>

<p align="center">
  <strong>English</strong> | <a href="./README.zh-CN.md">简体中文</a>
</p>

---

## 1. Features & Supported Platforms

**Chroma9** combines real-time Lo-Fi video post-processing, film emulation, retro playback FX, and custom typography overlays into a unified cross-platform workflow across **Linux**, **Windows**, and **Android**.

### Supported Platforms

| Platform | Tech Stack | Distribution Format | Minimum Requirements |
| :--- | :--- | :--- | :--- |
| **Linux (x86_64)** | Python + PySide6 + FFmpeg | `Chroma9-x86_64.AppImage` / Source | Wayland (KDE Plasma 6) or X11 |
| **Windows (x86_64)** | Python + PySide6 + FFmpeg | `Chroma9.exe` (onefile) / `Chroma9-windows-onedir.zip` / Source | Windows 10 / 11 (64-bit) |
| **Android** | Kotlin + Jetpack Compose + MediaCodec/MediaMuxer | `Chroma9.apk` / `Chroma9-debug.apk` (`com.lunaticbaka.chroma9`) | Android 8.0+ (API 26+), `arm64-v8a` / `armeabi-v7a` / `x86` / `x86_64` |

### Core Features

- **Real-Time Comparison Preview**:
  - Side-by-side split, interactive pixel-aligned split-wipe divider, and one-click **Baseline Bypass** (view untouched original without locking controls).
  - Pinch-to-zoom, pan, and click-to-fullscreen preview on Android; live frame scrub & 3-second clip preview on desktop.
- **Per-Item Independent Multi-Media Workflow**:
  - Import multiple videos and photos into the top media strip; every item independently stores its own color grading, retro FX, and custom text settings with status tags, single-item reset, apply-to-all baseline, and single/batch export.
- **Built-in Neo-Retro Style Presets**:
  - **Wong Kar-Wai HK** (`14 fps` step-print + `tmix` 4-frame trails → `24 fps` output, cyan shadows & neon-warm highlights, halation bloom, vignette)
  - **VLC Vintage Playback** (bilinear downscale-bounce softness, low-bitrate muted chroma & edge softening)
  - **JP Cold Film**, **Night Walk DV**, **Sunset Vintage**, **Low-Res Retro**, and **Neutral Reset**, with JSON preset import/export and live FFmpeg CLI export on desktop.
- **Fine-Grained Grading, Optics & Retro FX**:
  - **Tone & Color**: Brightness, contrast, gamma, black lift/fade, highlight roll-off, saturation, shadow/highlight color temperature split, green→cyan shift, global hue, plus click-to-type clamped numeric input on every slider.
  - **Lo-Fi Optics**: Downscale bounce width, highlight bloom/halation (threshold, sigma, opacity), horizontal/vertical chromatic aberration, film grain, and vignette.
  - **Motion & Retro Playback**: Step-Print FPS + weighted `tmix` trails, VLC playback softness, CRT scanlines, left/right warm film light leaks, VHS bottom head-switch tracking softness, and classic amber corner date stamp.
  - **Streamlined Custom Free Text Layer**: One-click quick-fill templates, auto-enable on edit, safe margins (`4.5%–5%`), CJK + Latin font support, position/size/color controls, and collapsible XY/stroke/shadow/time-window options.
- **Self-Contained Runtime & Media Flow**:
  - **Desktop**: `ffmpeg_manager.py` resolves `LOFI_FFMPEG_BIN` → local `bin/` → automatic static FFmpeg fetch into `bin/` → system `PATH` fallback, with filter/encoder capability self-checks (`drawtext`, `geq`, `tmix`, `curves`, `gblur`, `libx264`). Includes optional ADB camera pull & batch queue.
  - **Android**: Native SAF / Photo Picker multi-select import, cache-first export → `MediaStore` (`Pictures/LoFiStudio` & `Movies/LoFiStudio`) with `{stem}_lofi.{ext}` naming, H.264 hardware/software encoding + lossless AAC audio passthrough, and fixed V1+V2+V3 APK signing for seamless upgrades.

---

## 2. Installation

Download prebuilt packages from the [GitHub Releases](https://github.com/LunaticBaka9/Chroma9/releases) page.

### Windows (`x86_64`)

Choose either distribution:
- **Single-file (`Chroma9.exe`)**: Download and double-click `Chroma9.exe` directly.
- **Directory bundle (`Chroma9-windows-onedir.zip`, faster startup)**: Extract the zip and run `Chroma9\Chroma9.exe`.

> **FFmpeg Note**: On first launch without a local `bin\ffmpeg.exe`, Chroma9 automatically downloads a static GPL FFmpeg build into the sibling `bin\` folder (or falls back to `ffmpeg` in system `PATH` / `LOFI_FFMPEG_BIN`).

### Linux (`x86_64`)

Download `Chroma9-x86_64.AppImage`, grant execute permission, and run:

```bash
chmod +x Chroma9-x86_64.AppImage
./Chroma9-x86_64.AppImage
```

> If FUSE is unavailable in your environment, run with:
> ```bash
> APPIMAGE_EXTRACT_AND_RUN=1 ./Chroma9-x86_64.AppImage
> ```
> Like Windows, FFmpeg is automatically fetched into `bin/` beside the AppImage on first run if not already present (or set `LOFI_FFMPEG_BIN=/path/to/ffmpeg`).

### Android (8.0+ / API 26+)

- **Direct Install on Phone**: Download **`Chroma9.apk`** (recommended release build, ~11 MB) or `Chroma9-debug.apk` from Releases, tap to install, and allow installing from unknown sources if prompted.
- **Install via ADB**:
  ```bash
  adb install -r Chroma9.apk
  ```
- **Droidloom (Linux Wayland Android Runtime)**:
  ```bash
  droidloomctl install Chroma9-debug.apk
  droidloomctl launch com.lunaticbaka.chroma9
  ```

---

## 3. Building from Source

### Clone the Repository

```bash
git clone https://github.com/LunaticBaka9/Chroma9.git
cd Chroma9
```

### Desktop (Linux / Windows)

#### Run Directly from Source

Requires **Python 3.10+** and **PySide6**:

```bash
pip install PySide6
python3 main.py
```

On Linux, you can also run `./run.sh`. FFmpeg will auto-download into `bin/` on first run (or use your system `ffmpeg` in `PATH`).

#### Package Linux AppImage

Requires `PySide6`, `Pillow`, `pyinstaller`, and `mksquashfs` (`appimagetool` is fetched automatically into `tools/` if absent):

```bash
uv venv .venv-build
uv pip install --python .venv-build/bin/python PySide6 Pillow pyinstaller

# Light mode (auto-fetches FFmpeg at runtime)
.venv-build/bin/python build_package.py --target appimage --mode light --out dist

# Embedded mode (bundles local bin/ffmpeg & bin/ffprobe offline)
.venv-build/bin/python build_package.py --target appimage --mode embedded --out dist
```

Output: `dist/Chroma9-x86_64.AppImage`.

#### Package Windows `.exe` (`onedir` & `onefile`)

On a Windows 10/11 machine (or Windows VM):
- **One-click script**: Run `build_win10.bat` (auto-bootstraps standalone Python 3.11 via `uv.exe` if present, or uses system Python 3, then builds both `onedir` and `onefile`).
- **Manual build**:
  ```bat
  pip install PySide6 Pillow pyinstaller
  python build_package.py --target windows-onedir --mode light --out dist
  python build_package.py --target windows-onefile --mode light --out dist
  ```

Outputs: `dist\Chroma9\Chroma9.exe` (`onedir`) and `dist\Chroma9.exe` (`onefile`).

### Android (`android/`)

Requires **JDK 17+ / 21** and **Android SDK (API 35, Build-Tools 35.0.0)**.

1. **Configure SDK path**: Create `android/local.properties`:
   ```properties
   sdk.dir=/path/to/Android/Sdk
   ```
2. **(Optional) Fixed Local Signing Keystore**: Copy `android/keystore.properties.example` to `android/keystore.properties` (git-ignored) and point `storeFile` to your `.jks` keystore so both `debug` and `release` builds share a consistent V1+V2+V3 signature across machines:
   ```properties
   storeFile=keystore/lofi-studio.jks
   storePassword=YOUR_PASSWORD
   keyAlias=lofi-studio
   keyPassword=YOUR_PASSWORD
   ```
3. **Build APKs**:
   ```bash
   cd android
   ./gradlew assembleDebug assembleRelease
   ```
   Outputs:
   - `android/app/build/outputs/apk/debug/Chroma9-debug.apk`
   - `android/app/build/outputs/apk/release/Chroma9.apk`
4. **Build & Deploy to Droidloom**:
   ```bash
   ./android/build_and_deploy_droidloom.sh
   ```
5. **Run Connected Video Export E2E Instrumentation Tests**:
   ```bash
   cd android
   ./gradlew connectedDebugAndroidTest
   ```
