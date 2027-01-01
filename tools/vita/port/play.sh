#!/bin/sh
# Plays one Vita game on the RG DS, from the Ports shelf:  play.sh <game folder under games/>
#   games/<ID>/app     the game, decrypted (Vita3K's ux0/app/<ID>)
#   games/<ID>/patch   a translation, laid out like app (what goes in ux0:rePatch/<ID> on a Vita); optional
#   games/<ID>/addcont downloaded content, decrypted; optional
#   games/<ID>/eboot.elf, libc.elf   the decrypted programs (Vita3K, ELF Dumping)
#   games/<ID>/save    made here
# games/<ID>/settings.sh may set anything below.
cd "$(dirname "$0")" || exit 1
B=$PWD; G=$B/games/$1; Y=/usr/lib/banana/yabadabadoo; O=$B/options.conf
# The settings menu's file, one for all the games. The clocks: 0 full, 1 balanced, 2 saving (to begin with).
[ -f "$O" ] || printf 'fps=0\nclock=2\nframe=1\nsharp=1\n' > "$O"
if [ -z "${PERF:-}" ]; then case $(sed -n 's/^clock=//p' "$O") in 0*) PERF=performance ;; 1*) PERF=balanced ;; *) PERF=powersave ;; esac; fi
mkdir -p "$G/save" "$G/cache"
[ -f "$G/run.log" ] && mv -f "$G/run.log" "$G/run-previous.log"
exec > "$G/run.log" 2>&1
# A patched program that is not encrypted goes before the original.
E=$G/eboot.elf
if [ -f "$G/patch/eboot.bin" ]; then
  if [ ! -f "$G/cache/patched.elf" ] || [ "$G/patch/eboot.bin" -nt "$G/cache/patched.elf" ]; then   # -nt alone is false in busybox when the second file is missing
    N=$G/cache/patched.elf.new; python3 selfelf.py "$G/patch/eboot.bin" "$N"; c=$?   # under its own name only once the card has it
    if [ $c = 0 ]; then sync; mv -f "$N" "$G/cache/patched.elf"; else rm -f "$N" "$G/cache/patched.elf"; [ $c = 3 ] && echo "the patch's eboot.bin is encrypted: playing the original program" || echo "the patch's eboot.bin could not be read: playing the original program"; fi
  fi
  [ -f "$G/cache/patched.elf" ] && E=$G/cache/patched.elf
fi
[ -f "$E" ] || { echo "no $E"; exit 1; }
export DCRT_APP0="$G/app" DCRT_PATCH="$G/patch" DCRT_ADDCONT="$G/addcont" DCRT_SAVE="$G/save" DCRT_LANG=japanese DCRT_NO_QUIT_COMBO=1   # Select+Start is the game's: the system has its own way out (F+Start, or the bottom screen)
export DCRT_HEADLESS=0 DCRT_SDL_LIB="$B/libdcglshim.so" DCRT_GL_FORWARDER=1 DCRT_RING=unsync DCRT_UNIFORM_FS_NEAREST=0 DCRT_STORE_EXIT=0 DCRT_RES_SCALE=0.6667 DCRT_PERF_SECONDS=1 DCRT_TRACE_INPUT=1   # the last two are for run.log: the speed of every second, and the buttons
export DCGL_REAL_SDL="$B/libsdlmini.so" DCGL_SERVER="$B/server.sh" DCGL_SDL64=/usr/lib/libSDL2-2.0.so.0 SDL_VIDEODRIVER=kmsdrm
export ALSA_CONFIG_PATH=$Y/alsa.conf ALSA_PLUGIN_DIR=$Y/lib/alsa-lib MESA_SHADER_CACHE_DIR="$G/cache"
# The settings menu: the button beside the RG logo (309), as in the PS2 port. F is the system's own.
export DCRT_OPTIONS_FILE="$O" DCRT_MENU_KEY=${DCRT_MENU_KEY:-309}
for f in /usr/share/banana/easypsp-2.0/psp/assets/NotoSansCJKkr-Regular.otf /usr/lib/banana/lizahar3dsen/fonts/Galmuri11.ttf; do [ -f "$f" ] && { export DCRT_UI_FONT=$f; break; }; done
# Above and below the picture: the Vita's own front in the game's colour (frames.py); off in the settings menu.
export DCRT_FRAME="$B/frames/$1.rgb"; [ -f "$DCRT_FRAME" ] || DCRT_FRAME=$B/frames/other.rgb
# Screenshots and films, where the system keeps its own.
export DCRT_CAPTURE_DIR=/data/screenshots DCRT_CAPTURE_NAME="$1"; mkdir -p "$DCRT_CAPTURE_DIR"
[ -f "$G/settings.sh" ] && . "$G/settings.sh"
[ -n "${PLAY_SETTINGS:-}" ] && . "$PLAY_SETTINGS"   # of one test run (cardrun.sh)
L=; [ -f "$G/libc.elf" ] && L=1
banana-perf $PERF
export SRW_VITA_RUN=$$
rm -f "$G/cache/dcrt_report"   # asked for in the settings menu (gxm.cpp) and not served
cd "$G/cache" || exit 1   # the translated shaders are kept here
set -- "$Y/lib/ld-linux-armhf.so.3" --library-path "$Y/lib:$B/lib32" "$B/dcrt" --run ${L:+--lib "$G/libc.elf"} "$E"
if [ -z "${BANANA_DRM_LEASE_FD:-}" ] && [ -f "$B/lease32.py" ]; then set -- python3 "$B/lease32.py" "$@"; fi   # not from the menu: a test
"$@"
echo "exit $?"
# Its display server ends by itself, once a film that was still going is saved. Only this game's: another may have begun.
mine() { for p in $(pidof dcgl-server); do tr '\0' '\n' < "/proc/$p/environ" 2>/dev/null | grep -qx "SRW_VITA_RUN=$$" && echo "$p"; done; }
n=0; while [ -n "$(mine)" ] && [ $n -lt 50 ]; do sleep 0.2; n=$((n+1)); done
for p in $(mine); do kill "$p"; done
