#!/bin/bash
# launch.sh <srwz-kr folder> <this set>: the menu, then the game. Started by the Ports entry (entry.sh), which reads the exit code:
# 10 the player left, 4 start over (an update, or another set), 72 no screen, 73 the game file does not open; the rest is a failure.
set -eu
base=$1 E=$2
cd "$base"
mkdir -p logs disc
if [ -f logs/display.log ]; then mv -f logs/display.log logs/display-previous.log; fi
exec > logs/display.log 2>&1
for file in "$E/srw-engine" "$E/libarmvu.so" games.txt; do
    [ -s "$file" ] || { echo "Missing $file"; exit 70; }
done
echo "display build=ps2-${E##*/}"
# Pictures, sound and maps come from the disc image as they are needed; the boot program is copied out into memory.
export PS2X_BOOT_DIR=/tmp/srwz-boot
# BananaOS leases the top panel to a port (BANANA_DRM_LEASE_FD) while its menu keeps the bottom one and DRM master; its shim
# hands a copy of the lease to a program that opens /dev/dri/card0 itself.
shim=/usr/lib/banana/banana-leaseshim.so
if [ -n "${BANANA_DRM_LEASE_FD:-}" ] && [ -f $shim ]; then export LD_PRELOAD="$shim${LD_PRELOAD:+ $LD_PRELOAD}"; fi
export PS2X_STOP_FILE="$base/logs/display-stop" PS2X_CRASH_DUMP="$base/logs/display-crash" PS2X_VU1_JIT_LIB="$E/libarmvu.so"
# Compiled shaders are kept, so an effect stutters only the first time it is ever shown.
export MESA_SHADER_CACHE_DIR="$base/shader-cache" MESA_SHADER_CACHE_MAX_SIZE=64M
export PS2X_GS_BACKEND=gpu SRWZ_STABLE_Y=1
# Smooth edges start on.
export PS2X_OPTIONS_FILE="$base/options.conf" PS2X_RECORD_DIR="$base/records"
[ -f "$PS2X_OPTIONS_FILE" ] || printf 'fps=0\nsmooth=1\nmusic=1\n' > "$PS2X_OPTIONS_FILE"
noto=/usr/share/banana/easypsp-2.0/psp/assets/NotoSansCJKkr-Regular.otf
for font in /usr/lib/banana/lizahar3dsen/fonts/Galmuri11.ttf $noto; do
    if [ -f "$font" ]; then export PS2X_OVERLAY_FONT=$font; break; fi
done
if [ -f $noto ]; then export PS2X_MENU_FONT=$noto; fi

screen() { # a page of text, drawn by pick; 0 = A, 1 = B
    local c=0; LD_PRELOAD=${shim} SDL_VIDEODRIVER=kmsdrm "$E/pick" "$@" || c=$?; return $c
}
text=/tmp/srw-ps2-text
update() {
    echo "update: asked"
    if python3 "$E/update.py" --page look > $text && screen --ask $text '새 버전 확인'; then
        local c=0; rm -f /tmp/srw-ps2-newer
        python3 "$E/update.py" --look | screen --show || c=$?   # 3: the player stopped it
        if [ $c != 3 ] && [ -s /tmp/srw-ps2-newer ] && screen --ask /tmp/srw-ps2-newer '받기'; then
            python3 "$E/update.py" --get | screen --show || true
        fi
    elif python3 "$E/update.py" --page switch > $text && screen --ask $text '바꾸기'; then
        python3 "$E/update.py" --switch
    fi
}
# Which game: the images here and in roms/ps2 (games.txt says which is which).
cd disc
pick=/tmp/srwz-pick; rm -f $pick; status=0
if [ ! -e "$E/menu" ]; then export SRW_MENU_FILE="$E/menu"; fi
PS2X_BOOT_CRC= SRW_UPDATE=1 "$E/srw-engine" --menu "$base/games.txt" $pick "$base" "${SRW_ROMS:-/data/roms/ps2}" || status=$?
echo "menu: $status"
# A player who answers at once is gone before the engine notes that its menu came up.
case $status in 0|4|10) [ -e "$E/menu" ] || touch "$E/menu" || true ;; esac
case $status in
    0) ;;
    4) update >> "$base/logs/update.log" 2>&1 || true; exit 4 ;;
    *) exit $status ;;
esac
{ read -r runner; read -r image; read -r PS2X_BOOT_CRC; } < $pick
export PS2X_BOOT_CRC
echo "chosen: $runner $image $PS2X_BOOT_CRC"
echo "$runner" > "$base/logs/last-run"   # from here on a failure is one of this game
# Every game keeps saves and a program list of its own; those of Z are where they always were.
if [ "$runner" = srwz-display ]; then
    export PS2X_MC_ROOT="${PS2X_MC_ROOT:-$base/disc/mc0}" SRWZ_PROGRAM_LIST="$base/programs.txt"
else
    export PS2X_MC_ROOT="$base/saves/$runner/mc0" SRWZ_PROGRAM_LIST="$base/programs-$runner.txt"
    mkdir -p "$PS2X_MC_ROOT" "$base/saves/$runner/mc1"
fi
# A card that has no list of its own yet starts with the one that came with this set.
if [ ! -s "$SRWZ_PROGRAM_LIST" ] && [ -s "$E/programs/$runner.txt" ]; then cp "$E/programs/$runner.txt" "$SRWZ_PROGRAM_LIST"; fi
cards=$(dirname "$PS2X_MC_ROOT") to="$base/save-backups/$runner"
pack() { # pack <file>: both memory cards
    set -- "$1" mc0; if [ -d "$cards/mc1" ]; then set -- "$@" mc1; fi
    local file=$1; shift
    mkdir -p "$to" && tar -C "$cards" -czf "$to/.new" "$@" && gzip -t "$to/.new" && mv -f "$to/.new" "$file" || { rm -f "$to/.new"; return 1; }
}
saved() { [ -d "$cards/mc0" ] && [ -n "$(find "$cards/mc0" -type f | head -n 1)" ]; }
# Before this game first runs with a new set: a copy that the five below do not push out. Without it the game does not start.
before="$to/before-${E##*/}.tar.gz"
if [ ! -e "$E/good.$runner" ] && [ ! -e "$before" ] && saved; then
    if ! pack "$before"; then
        printf '세이브를 백업하지 못했습니다\n새 버전으로 처음 시작하기 전에 세이브를 따로 남겨 둡니다. 카드의 빈 공간을 확인해 주세요.' > $text
        screen --tell $text || true; exit 4
    fi
    ls -1t "$to"/before-*.tar.gz | grep -vxF "$before" | tail -n +2 | while read -r old; do rm -f "$old"; done
fi
# The saves as they were before this start, when they changed since the last copy: the last five, by name; never the new
# one, whatever the clock says. Never a reason not to play.
keep_saves() {
    local sum new
    saved || return 0
    sum=$(cd "$cards" && find mc0 mc1 -type f 2> /dev/null | sort | while read -r f; do md5sum "$f"; done | md5sum | cut -d' ' -f1)
    [ "$sum" != "$(cat "$to/last" 2> /dev/null || true)" ] || return 0
    new=$to/$(date +%Y%m%d-%H%M%S).tar.gz; pack "$new" || return 1
    echo "$sum" > "$to/last"
    ls -1 "$to"/[0-9]*.tar.gz | grep -vxF "$new" | sort -r | tail -n +5 | while read -r old; do rm -f "$old"; done
    echo "saves copied to $to"
}
keep_saves || echo "the saves could not be copied"
# Settings of this game, one NAME=value a line: the player's own, those that belong to the game file, those of this set. The
# first one counts; one given from outside stays.
for file in "$base/my-$runner.conf" "$base/games/$runner.conf" "$E/settings/$runner.conf"; do
    [ -f "$file" ] || continue
    while IFS='=' read -r name value || [ -n "$name" ]; do
        value=${value%$'\r'}   # a file from Windows
        case "$name" in SRWZ_*|PS2X_*) ;; *) continue ;; esac
        if [ -z "$(printenv "$name" || true)" ]; then export "$name=$value" && echo "setting $name=$value" || echo "not a setting: $name"; fi
    done < "$file"
done
# What none of them set. VU1 (the 3D vertex work) goes through the recompiler in libarmvu.so, on a thread of its own.
export PS2X_VU1_JIT=${PS2X_VU1_JIT:-1} PS2X_VIF1_THREAD=${PS2X_VIF1_THREAD:-1} PS2X_BATCH_TIMING=${PS2X_BATCH_TIMING:-4096}
# When the device falls behind, the console's clock slows down with it (never below a quarter).
export PS2X_SLOW_CLOCK=${PS2X_SLOW_CLOCK:-0.25} PS2X_AUDIO_SPU2=${PS2X_AUDIO_SPU2:-1} PS2X_MUTE=${PS2X_MUTE:-0} PS2X_PERF_LOG=${PS2X_PERF_LOG:-2}
# The settings menu opens with the back button, beside F (F is the system's own).
export PS2X_MENU_KEY=${PS2X_MENU_KEY:-309} SRWZ_SCALE_Y=${SRWZ_SCALE_Y:-1} SRWZ_PARTIAL_TEX=${SRWZ_PARTIAL_TEX:-1}
# A log for each game, and the one before it.
log="$base/logs/$runner.log"
if [ -f "$log" ]; then mv -f "$log" "$base/logs/$runner-previous.log"; fi
cp "$base/logs/display.log" "$log"
exec >> "$log" 2>&1
if [ ! -e "$E/good.$runner" ]; then export SRW_GOOD_FILE="$E/good.$runner"; fi
SRW_GAME="$base/games/$runner.so" exec "$E/srw-engine" "$image"
