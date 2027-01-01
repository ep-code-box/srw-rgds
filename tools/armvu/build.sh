#!/usr/bin/env bash
# libarmvu.so, PCSX2's VU1 recompiler as a library. Its sources are ARMSX2 3.0.3 (github.com/ARMSX2/ARMSX2, commit 3df0d59) with
# tools/armvu.patch, in SRWZ-native/local/armvu/src; first ARMVU_TARGET=armvu tools/armvu-build.sh builds them in local/armvu/build.
# This links them again without what VU1 does not need, and with our ArmVu.cpp: SRWZ-native/local/vujit/lib/libarmvu.so.
set -euo pipefail
T=$(cd "$(dirname "$0")" && pwd); L=$(cd "$T/../../SRWZ-native/local" && pwd); O=$L/vujit/lib; mkdir -p "$O"; cp "$T/nolib.c" "$O/"; cd $L/armvu/build
own=$L/vujit/src/armvu/ArmVu.cpp; [ -f "$own" ] || own=$L/armvu/src/armvu/ArmVu.cpp   # the one that is worked on, where there is one
ninja -t commands armvu > $O/cmds
for f in ArmVu.cpp StubHost.cpp RecompilerTestEnvironment.cpp; do
  c=$(grep -- "-c .*/$f\$" $O/cmds | head -1)
  c=$(printf '%s' "$c" | sed -E "s# -Xclang -include-pch -Xclang [^ ]+\.pch##; s# -MD -MT [^ ]+ -MF [^ ]+##; s# -o [^ ]+\.o # -o $O/$f.o #; s#$L/armvu/src/armvu/ArmVu.cpp#$own#")
  rm -f "$O/$f.o"; bash -c "$c -ffunction-sections -fdata-sections" > "$O/$f.log" 2>&1 || { grep -E "error" "$O/$f.log" | head; exit 1; }
done
cc=$(grep -- "-c .*/ArmVu.cpp$" $O/cmds | head -1 | awk '{print $1}')
"${cc%++}" --target=aarch64-linux-gnu --sysroot=$L/sdk -O2 -fPIC -c $O/nolib.c -o $O/nolib.o
c=$(grep -- "-o bin/libarmvu.so" $O/cmds)
c=$(printf '%s' "$c" | sed -E "s#armvu/CMakeFiles/armvu.dir/[^ ]*/([A-Za-z]+\.cpp)\.o#$O/\1.o#g; s#armvu/CMakeFiles/armvu.dir/(ArmVu\.cpp)\.o#$O/\1.o#; s# -o bin/libarmvu.so# -Wl,--gc-sections -Wl,--as-needed -o $O/libarmvu.full.so $O/nolib.o#")
bash -c "$c"
/opt/homebrew/opt/llvm/bin/llvm-strip -o $O/libarmvu.so $O/libarmvu.full.so
# The source paths in its messages, without this computer's user: same length.
python3 - "$O/libarmvu.so" "$HOME/" <<'PY'
import sys
f, home = sys.argv[1], sys.argv[2].encode(); d = open(f, 'rb').read(); new = b'/' + b'-' * (len(home) - 2) + b'/'
open(f, 'wb').write(d.replace(home, new))
PY
ls -la $O; /opt/homebrew/opt/llvm/bin/llvm-readelf -d $O/libarmvu.so | grep NEEDED
