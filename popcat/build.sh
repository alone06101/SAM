#!/usr/bin/env bash
# 在 Linux 上重编 dex（设备上不需要跑）
# 依赖：javac + Android build-tools 的 d8 + android.jar
set -e
AJ=${ANDROID_JAR:-/opt/android-sdk/platforms/android-37.0/android.jar}
D8=${D8:-/opt/android-sdk/build-tools/37.0.0/d8}
cd "$(dirname "$0")"
for n in Loader KsTest; do
  rm -rf /tmp/sam_build_$n && mkdir -p /tmp/sam_build_$n/out
  javac -cp "$AJ" -d /tmp/sam_build_$n/out "src/$n.java"
  "$D8" --lib "$AJ" --output /tmp/sam_build_$n $(find /tmp/sam_build_$n/out -name '*.class')
  cp /tmp/sam_build_$n/classes.dex "dex/$(echo $n | tr '[:upper:]' '[:lower:]').dex"
  echo "[ok] dex/$(echo $n | tr '[:upper:]' '[:lower:]').dex"
done
