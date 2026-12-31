#!/bin/sh
# Boots a game installed in Vita3K on this Mac, without picture or sound, to see how far it gets before the RG DS is free:
#   tools/vita/macrun.sh <game ID> <seconds> [NAME=value ...]        (the log goes to standard output)
# GAME=<folder> before the command: a game vitaunpack and selfelf.py opened (app, eboot.elf, libc.elf), not Vita3K's; somewhere under your home.
# HIDE=DATA/movie before the command: the game sees that folder empty.
# KEEP=film.nv12 before the command: that file of the run is copied to the folder you are in.
# SAVE=<folder> before the command: the save starts as a copy of that folder, and what the run leaves goes back there.
# Runs the 32-bit ARM build under qemu-arm in a throwaway container (docker; vita/build/qemu/qemu-arm-static comes from
# Ubuntu's qemu-user-static package). Reads the game from Vita3K's folders and changes nothing there.
set -eu; OUT=$PWD; [ -z "${GAME:-}" ] || GAME=$(cd "$GAME" && pwd); cd "$(dirname "$0")/../.."; R=$PWD; V="$HOME/Library/Application Support/Vita3K/Vita3K"
case "${1:-}" in [A-Z][A-Z][A-Z][A-Z][0-9][0-9][0-9][0-9][0-9]) ;; *) echo 'the first word is the game ID, like PCSG00495'; exit 1;; esac
[ $# -ge 2 ] || { echo "how many seconds?"; exit 1; }
I=$1; T=$2; N=boot-$1-$$; shift 2; for v in "$@"; do shift; set -- "$@" -e "$v"; done
A="$V/fs/ux0/app/$I"; D="$V/elfdumps/$I"; if [ -n "${GAME:-}" ]; then A=$GAME/app; D=$GAME; fi; Q=vita/build/qemu/qemu-arm-static
[ -d "$A" ] || { echo "$I is not installed in Vita3K"; exit 1; }
ls "$D"/*eboot.elf > /dev/null 2>&1 || { echo "no ELF dump of $I: turn on Settings > Debug > ELF Dumping in Vita3K and start the game once"; exit 1; }
[ -f $Q ] || { echo "$Q is missing"; exit 1; }
# qemu starts the program itself and finds its loader under -L: started by hand, the loader sits where the program's code has to go.
P=$(mktemp -d); trap 'rm -rf "$P"; docker rm -f "$N" > /dev/null 2>&1 || true' EXIT; trap 'exit 130' INT TERM; mkdir "$P/lib"
L=vita/sysroot32/usr/lib/arm-linux-gnueabihf
cp -L $L/ld-linux-armhf.so.3 $L/libc.so.6 $L/libm.so.6 $L/libgcc_s.so.1 vita/lib32/libz.so.1 "$P/lib/"
cp $Q vita/build/dcrt/dcrt "$P/"; new() { ls -t "$D"/*"$1" 2>/dev/null | head -1; }   # Vita3K keeps the dumps of older versions
cp "$(new eboot.elf)" "$P/eboot.elf"; X=; f=$(new libc.elf); if [ -n "$f" ]; then cp "$f" "$P/libc.elf"; X='--lib libc.elf'; fi
docker create --network none --cpus 1 --cpu-shares 128 --memory 2g --name "$N" --init --mount "type=bind,src=$A,dst=/app,readonly" -w /w ${HIDE:+--mount "type=tmpfs,dst=/app/$HIDE"} \
  -e DCRT_HEADLESS=1 -e DCRT_AUDIO=0 -e DCRT_APP0=/app -e DCRT_TRACE_LAST=1 "$@" ubuntu:24.04 \
  sh -c "mkdir -p save; timeout -s TERM -k 5 $T ./qemu-arm-static ${QEMU_OPTS:-} -L /w -E LD_LIBRARY_PATH=/w/lib ./dcrt --run $X eboot.elf; echo exit \$?" > /dev/null
docker cp -q "$P/." "$N:/w"; [ ! -d "${SAVE:-}" ] || docker cp -q "$SAVE" "$N:/w/save"; nice -n 15 docker start -a "$N" 2>&1 & wait $! || true
[ -z "${SAVE:-}" ] || { rm -rf "$P/save"; docker cp -q "$N:/w/save" "$P/save" && mkdir -p "$SAVE" && cp -R "$P/save/." "$SAVE/"; }
[ -z "${KEEP:-}" ] || docker cp -q "$N:/w/$KEEP" "$OUT/"
