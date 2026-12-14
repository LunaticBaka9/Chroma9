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

APK_PATH="$SCRIPT_DIR/app/build/outputs/apk/debug/app-debug.apk"
echo "[Lo-Fi Studio Android] Built APK: $APK_PATH"

if command -v droidloomctl >/dev/null 2>&1; then
  echo "[Lo-Fi Studio Android] Installing via droidloomctl..."
  droidloomctl install "$APK_PATH"
  echo "[Lo-Fi Studio Android] Launching com.lofistudio.android..."
  droidloomctl launch com.lofistudio.android
else
  echo "[Lo-Fi Studio Android] droidloomctl not found in PATH; skipping install."
fi
