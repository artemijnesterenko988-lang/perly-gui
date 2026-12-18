#!/usr/bin/env bash
set -euo pipefail

LWJGL_REF="wip/rebase_3.3.3"
LWJGL_COMMIT="39272d4d0ca119379024e3ca7207699fd3fce237"
LWJGL_REPO="https://github.com/PojavLauncherTeam/lwjgl3.git"
NDK_VERSION="27.2.12479018"
WORK_DIR="${RUNNER_TEMP:-/tmp}/perly-lwjgl-android"

sudo apt-get update
sudo apt-get install -y ant wget unzip make autoconf libtool

rm -rf "$WORK_DIR"
git clone --depth 1 --branch "$LWJGL_REF" "$LWJGL_REPO" "$WORK_DIR"
test "$(git -C "$WORK_DIR" rev-parse HEAD)" = "$LWJGL_COMMIT"
cd "$WORK_DIR"

# Align every generated ELF load segment for Android devices using 16 KB pages.
python3 - <<'PY'
from pathlib import Path
p = Path("config/linux/build.xml")
s = p.read_text(encoding="utf-8")
needle = '<arg line="-z noexecstack"/>'
replacement = needle + '\n                <arg line="-Wl,-z,max-page-size=16384"/>'
if s.count(needle) != 1:
    raise SystemExit("Unable to locate the LWJGL Android linker flags")
p.write_text(s.replace(needle, replacement, 1), encoding="utf-8")

p = Path("ci_build_android.bash")
s = p.read_text(encoding="utf-8")
s = s.replace('wget -nc $POJAV_NATIVES/libopenal.so -P $LWJGL_NATIVE/openal\n', '')
s = s.replace('wget -nc "https://github.com/PojavLauncherTeam/shaderc/releases/download/v2024.2-pojav/libshaderc-$NDK_ABI.zip"\nunzip -o libshaderc-$NDK_ABI.zip -d $LWJGL_NATIVE/shaderc\n', '')
needle = '  -Dbinding.assimp=false \\\n'
extra = (
    '  -Dbinding.assimp=false \\\n'
    '  -Dbinding.freetype=false \\\n'
    '  -Dbinding.openal=false \\\n'
    '  -Dbinding.shaderc=false \\\n'
)
if s.count(needle) != 1:
    raise SystemExit("Unable to locate LWJGL binding switches")
s = s.replace(needle, extra, 1)
p.write_text(s, encoding="utf-8")
PY

export ANDROID_NDK_HOME="$ANDROID_HOME/ndk/${NDK_VERSION}"
export JAVA8_HOME="$JAVA_HOME"
export LWJGL_BUILD_ARCH=arm64
export SKIP_FREETYPE=1
bash ci_build_android.bash

NATIVE="$WORK_DIR/bin/libs/native/linux/arm64/org/lwjgl/nanovg/liblwjgl_nanovg.so"
test -s "$NATIVE"
readelf -h "$NATIVE" | grep -q 'AArch64'
if readelf -d "$NATIVE" | grep -Eq 'libc\.so\.6|ld-linux-aarch64|libpthread\.so'; then
  echo "Android NanoVG build unexpectedly links against glibc"
  exit 1
fi

python3 - "$NATIVE" <<'PY'
import struct
import sys
from pathlib import Path
b = Path(sys.argv[1]).read_bytes()
if b[:4] != b"\x7fELF" or b[4] != 2 or b[5] != 1:
    raise SystemExit("Expected a little-endian ELF64 library")
phoff = struct.unpack_from("<Q", b, 32)[0]
phentsize, phnum = struct.unpack_from("<HH", b, 54)
alignments = []
for i in range(phnum):
    off = phoff + i * phentsize
    p_type = struct.unpack_from("<I", b, off)[0]
    if p_type == 1:  # PT_LOAD
        alignments.append(struct.unpack_from("<Q", b, off + 48)[0])
if not alignments or min(alignments) < 16384:
    raise SystemExit(f"ELF is not 16 KB page aligned: {alignments}")
print(f"Android NanoVG verified: PT_LOAD alignments={alignments}")
PY

install -D "$NATIVE" "$GITHUB_WORKSPACE/android-nanovg-arm64.so"
