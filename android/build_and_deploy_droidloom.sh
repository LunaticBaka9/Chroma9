#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export JAVA_HOME="${JAVA_HOME:-/usr/lib/jvm/java-21-openjdk}"
export ANDROID_HOME="${ANDROID_HOME:-$HOME/Android/Sdk}"
GRADLE_BIN="${GRADLE_BIN:-$HOME/Android/gradle-dist/gradle-8.11.1/bin/gradle}"

cd "$SCRIPT_DIR"
if [[ -x "./gradlew" ]]; then
  ./gradlew assembleDebug
else
  "$GRADLE_BIN" assembleDebug
fi

APK_PATH="$SCRIPT_DIR/app/build/outputs/apk/debug/Chroma9-debug.apk"
echo "[Chroma9 Android] Built APK: $APK_PATH"

if command -v droidloomctl >/dev/null 2>&1; then
  echo "[Chroma9 Android] Installing via droidloomctl..."
  droidloomctl install "$APK_PATH"
  echo "[Chroma9 Android] Launching com.lunaticbaka.chroma9..."
  droidloomctl launch com.lunaticbaka.chroma9
else
  echo "[Chroma9 Android] droidloomctl not found in PATH; skipping install."
fi
