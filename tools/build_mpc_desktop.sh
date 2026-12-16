#!/usr/bin/env bash
# Build a port for the MPC desktop software (MPC 3 on Windows and macOS, 3.10.2 or later): the same VST2 plugin and the same
# MPC screen skin as the standalone build, which MPC 3 draws itself (Akai MPC Plugin SDK 1.2, docs/desktop-gui.md):
#   tools/build_mpc_desktop.sh path/to/vst.json [windows|macos]
# MPC_DESKTOP_SKIN=<skin folder> uses that built skin instead of the port's build/skin; MPC_DESKTOP_DATA=<folder> is copied in as
# the engine's data folder (vst.json MODULE_SUBDIR), as the device release ships it.
# Output: <vst.json folder>/build/mpc-desktop/<Manufacturer> - VST - <Name>/, a plugin folder for "<Documents>/MPC 3/VST2 Plugins"
# (or C:\ProgramData\Akai\MPC 3\VST2 Plugins, ~/Library/Application Support/Akai/MPC 3/VST2 Plugins):
#   plugin.json          name, manufacturer, uid, kind, ins/outs, "windows-intel64": <slug>-windows-x64.dll,
#                        "macOS-arm64"/"macOS-intel64": <Name>.vst (one universal bundle for both)
#   <slug>-windows-x64.dll or <Name>.vst/   wrapper/vst2_wrap.c around the engine, built with -DMPC_DESKTOP=1
#   Plugin Skins/, version.xml             from the device build (build_port.sh first), unchanged
# The binary sits at the folder root, like our device builds, so mpc_plugin_dir() finds the folder's files (sdk_zip.py says why).
# MPC 3 shows Plugin Skins/TUI.json scaled to 0.57 unless the skin also has GUI.json / GUI-Popout.json / GUI-ProgramEdit.json.
# windows (default): mingw-w64 (x86_64-w64-mingw32-gcc), static, so the DLL stands alone. macos: on a Mac (Xcode command line
# tools), universal (arm64 + x86_64), ad-hoc signed; MPC 3 is built to accept any valid signature.
set -euo pipefail
MV="$(cd "$(dirname "$0")/.." && pwd)"
CFG="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"
TARGET="${2:-windows}"
eval "$(python3 "$MV/tools/gen_vst.py" "$CFG" --shell)"
python3 "$MV/tools/gen_vst.py" "$CFG" --params-h
ADAPTER_SRC=""
[ -n "$ADAPTER" ] && ADAPTER_SRC="$MV/adapters/$ADAPTER/${ADAPTER}_engine.c"
cd "$ROOT"
SKINDIR=""   # MPC_DESKTOP_SKIN: a built skin folder from elsewhere (the release workflow's desktop-skin artifact)
[ -z "${MPC_DESKTOP_SKIN:-}" ] || SKINDIR="$(cd "$MPC_DESKTOP_SKIN" && pwd)"
[ -n "$SKINDIR" ] || for d in "$ROOT/$PORT"/build/skin/*" - VST - $NAME"; do [ -d "$d" ] && SKINDIR="$d"; done
[ -n "$SKINDIR" ] || { echo "no built skin in $PORT/build/skin: run build_port.sh first" >&2; exit 1; }
FOLDER="$(basename "$SKINDIR")"
SLUG="$(basename "$SO" .so)"
OUTDIR="$PORT/build/mpc-desktop"
OUT="$OUTDIR/$FOLDER"
OBJ="$OUTDIR/obj-$TARGET"
rm -rf "$OBJ"; mkdir -p "$OBJ" "$OUT"
case "$TARGET" in
  windows)
    T=x86_64-w64-mingw32
    command -v $T-gcc >/dev/null || { echo "windows needs mingw-w64 ($T-gcc)" >&2; exit 1; }
    CC=$T-gcc; CXX=$T-g++; STRIP=$T-strip; PIC="-include $MV/wrapper/win_compat.h"
    BIN="$SLUG-windows-x64.dll"; KEYS="windows-intel64"
    printf 'EXPORTS\n  VSTPluginMain\n  main=VSTPluginMain\n' > "$OBJ/exports.def"   # only the entry points (MPC 3 looks for VSTPluginMain)
    LINK="-shared -static -static-libgcc -static-libstdc++ $OBJ/exports.def"
    LIBS="${LIBS//-ldl/}"; LIBS="${LIBS//-lrt/}" ;;
  macos)
    [ "$(uname -s)" = Darwin ] || { echo "macos builds on a Mac (or a macOS GitHub runner)" >&2; exit 1; }
    MACFLAGS="-arch arm64 -arch x86_64 -mmacosx-version-min=10.13"
    CC="clang $MACFLAGS"; CXX="clang++ $MACFLAGS"; STRIP="strip -x"; PIC="-fPIC -fvisibility=hidden"
    BIN="$NAME.vst"; KEYS="macOS-arm64 macOS-intel64"
    LINK="-bundle"
    LIBS="${LIBS//-ldl/}"; LIBS="${LIBS//-lrt/}"
    CFLAGS="$(echo " $CFLAGS " | sed -E 's/ -m(fpu|cpu|arch|tune|float-abi)=[^ ]*//g')" ;;
  *) echo "target: windows or macos" >&2; exit 1 ;;
esac
OPT="-O2 -g0 $PIC -Wall -Wextra -Wno-unused-parameter -DMPC_DESKTOP=1 -DMPC_DESKTOP_VST2=1"
OBJS=""
CXXLINK=""
for f in $SOURCES; do
  o="$OBJ/${f//\//_}.o"
  case "$f" in
    *.cpp|*.cc|*.cxx) CXXLINK=1; $CXX $OPT -std=gnu++11 $CFLAGS -I"$MV/wrapper" -I"$PORT/build" -c "$f" -o "$o" ;;
    *) $CC $OPT -std=gnu11 $CFLAGS -I"$MV/wrapper" -I"$PORT/build" -c "$f" -o "$o" ;;
  esac
  OBJS="$OBJS $o"
done
for f in "$MV/wrapper/vst2_wrap.c" $ADAPTER_SRC; do
  o="$OBJ/$(basename "$f").o"
  $CC $OPT -std=gnu11 -I"$MV/wrapper" -I"$PORT/build" -c "$f" -o "$o"
  OBJS="$OBJS $o"
done
LD="$CC"; [ -z "$CXXLINK" ] || LD="$CXX"
rm -rf "$OUT/$BIN"
if [ "$TARGET" = macos ]; then
  mkdir -p "$OUT/$BIN/Contents/MacOS"
  WEAK="$(grep -ho '[a-z_0-9]*([^()]*) __attribute__((weak))' "$MV"/wrapper/*.h | sed -E 's/^([a-z_0-9]*)\(.*/-Wl,-U,_\1/' | sort -u | tr '\n' ' ')"
  $LD $LINK $OBJS $LIBS -lpthread $WEAK -o "$OUT/$BIN/Contents/MacOS/$NAME"   # -U: the engine's optional weak hooks may be absent
  $STRIP "$OUT/$BIN/Contents/MacOS/$NAME" || true
  cat > "$OUT/$BIN/Contents/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleExecutable</key><string>$NAME</string>
<key>CFBundleIdentifier</key><string>com.mpc-vst.$(echo "$SLUG" | tr -c 'A-Za-z0-9.-\n' '-')</string>
<key>CFBundleName</key><string>$NAME</string>
<key>CFBundlePackageType</key><string>BNDL</string>
<key>CFBundleSignature</key><string>????</string>
<key>CFBundleVersion</key><string>1.0</string>
</dict></plist>
EOF
  codesign --force --sign - "$OUT/$BIN"
else
  $LD $LINK $OBJS $LIBS -lpthread -o "$OUT/$BIN"
  $STRIP "$OUT/$BIN"
  echo "exported: $($T-objdump -p "$OUT/$BIN" | awk '/Ordinal\/Name Pointer/{f=1;next} f&&NF==0{f=0} f{print $NF}' | tr '\n' ' ')"
  echo "imports: $($T-objdump -p "$OUT/$BIN" | grep 'DLL Name' | awk '{print $3}' | tr '\n' ' ')"
fi
# the device build's skin, unchanged (MPC 3 draws it), and plugin.json with this build's keys added to what the folder has
rm -rf "$OUT/Plugin Skins"; cp -R "$SKINDIR/Plugin Skins" "$OUT/"
[ ! -f "$SKINDIR/version.xml" ] || cp "$SKINDIR/version.xml" "$OUT/"
SUBDIR="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("defines", {}).get("MODULE_SUBDIR", "").strip("\""))' "$CFG")"
if [ -n "$SUBDIR" ] && [ -n "${MPC_DESKTOP_DATA:-}" ]; then   # the engine's data (MODULE_SUBDIR) beside the binary, as on the MPC
  rm -rf "$OUT/$SUBDIR"; mkdir -p "$OUT/$SUBDIR"; cp -R "$MPC_DESKTOP_DATA"/. "$OUT/$SUBDIR"/
  echo "data: $(find "$OUT/$SUBDIR" -type f | wc -l) files in $SUBDIR"
fi
python3 - "$CFG" "$OUT/plugin.json" "$BIN" $KEYS <<'PY'
import json, os, sys
cfg, out, binary, keys = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:]
c = json.load(open(cfg))
pj = json.load(open(out)) if os.path.exists(out) else {}
fx = bool(c.get("effect"))
v = int(c.get("version", 1000))
vx = os.path.join(os.path.dirname(out), "version.xml")   # the release's own version text, when the device build wrote one
pj.update({"name": c["name"], "manufacturer": c["vendor"], "version": os.environ.get("VERSION") or "%d.%d.%d" % (v // 1000, v // 100 % 10, v % 100),   # (the release's, when given)
           "format": "vst2", "kind": "effect" if fx else "instrument", "uid": c["uid"],
           "numInputs": 2 if fx else 0, "numOutputs": 2})   # as the binary reports them (vst2_wrap.c)
for k in keys:
    pj[k] = binary
json.dump(pj, open(out, "w"), indent=2)
open(out, "a").write("\n")
print("plugin.json: " + json.dumps(pj))
PY
echo "mpc-desktop ($TARGET): $ROOT/$OUT"
