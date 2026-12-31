#!/bin/sh
# Runs a Vita game on the RG DS and prints its log.  tools/vita/run.sh [seconds] [NAME=value ...]        (no picture, no sound)
# With picture and sound:                            tools/vita/run.sh --screen [seconds] [NAME=value ...]   (vita/build.sh first)
#   in the clocks of the power saving profile, or PERF=balanced, performance ... before the command
# How fast the 32-to-64-bit bridge draws:            tools/vita/run.sh --bridge
# First time: tools/vita/run.sh --send <decrypted eboot ELF> <app folder> [libc ELF]   (goes to /tmp/vita, gone after a restart)
# A translation, read over the game from then on:    tools/vita/run.sh --patch <folder laid out like the game>   (install.py --unpack makes one; --patch none takes it away)
set -eu; O=$PWD; cd "$(dirname "$0")/../.."; H=${RGDS:-root@192.168.29.226}; B=vita/build
r() { ssh -i "$HOME/.ssh/rgds_ed25519" -o ConnectTimeout=8 -o BatchMode=yes "$H" "$@"; }
# Copying or running while another game or test runs makes both stutter.
if r 'ps | grep -E "srw|retroarch|peel|d[.]sh|ld-linux-armhf|dcgl-server" | grep -v grep'; then echo 'the device is in use'; exit 1; fi
if [ "${1:-}" = --send ]; then
  r 'rm -rf /tmp/vita/app /tmp/vita/libc.elf /tmp/vita/patch /tmp/vita/patched.elf; mkdir -p /tmp/vita/app'; r 'cat > /tmp/vita/eboot.elf' < "$2"
  if [ $# -gt 3 ]; then r 'cat > /tmp/vita/libc.elf' < "$4"; fi
  COPYFILE_DISABLE=1 tar -C "$3" --exclude .DS_Store --exclude ./eboot.bin --exclude ./sce_module --exclude ./sce_sys/package --exclude ./sce_pfs -cf - . | r 'tar -C /tmp/vita/app -xf -'; exit; fi
if [ "${1:-}" = --patch ]; then
  [ $# -ge 2 ] || { echo 'usage: --patch <folder> | none'; exit 1; }
  P=$2; case "$P" in /* | none) ;; *) P=$O/$P;; esac
  [ "$P" = none ] || [ -d "$P" ] || { echo "no folder $P"; exit 1; }
  r 'rm -rf /tmp/vita/patch /tmp/vita/patched.elf /tmp/vita/patched.elf.new'; if [ "$P" = none ]; then exit; fi
  r 'mkdir -p /tmp/vita/patch'; COPYFILE_DISABLE=1 tar -C "$P" --exclude .DS_Store --exclude '^./eboot.bin' -cf - . | r 'tar -C /tmp/vita/patch -xf -'
  if [ -f "$P/eboot.bin" ]; then   # the translation's program, if it is not encrypted
    t=$(mktemp); trap 'rm -f "$t"' EXIT
    if python3 -I tools/vita/port/selfelf.py "$P/eboot.bin" "$t"; then r 'cat > /tmp/vita/patched.elf.new && mv /tmp/vita/patched.elf.new /tmp/vita/patched.elf' < "$t"; else echo "the translation's eboot.bin is not used"; fi; fi
  exit; fi
M=none; case "${1:-}" in --screen | --bridge) M=$1; shift;; esac
for f in dcrt/dcrt dcrt/libsdlmini.so $([ $M = none ] || echo dcgl-server libdcglshim.so hello32); do [ -f "$B/$f" ] || { echo "$f is not built"; exit 1; }; done
r 'mkdir -p /tmp/vita/save'
COPYFILE_DISABLE=1 tar --no-xattrs -cf - -C "$PWD/$B/dcrt" dcrt libsdlmini.so -C "$PWD/$B" $([ $M = none ] || echo dcgl-server libdcglshim.so hello32) -C "$PWD/tools/vita" lease32.py server.sh -C "$PWD/vita" lib32 | r 'tar -C /tmp/vita -xof -'
T=20; case "${1:-}" in [0-9]*) T=$1; shift;; esac
Y='Y=/usr/lib/banana/yabadabadoo/lib; cd /tmp/vita; L=; [ -f libc.elf ] && L="--lib libc.elf"; E=eboot.elf; if [ -d patch ]; then export DCRT_PATCH=/tmp/vita/patch; [ -f patched.elf ] && E=patched.elf; fi; R="$Y/ld-linux-armhf.so.3 --library-path $Y:/tmp/vita/lib32"
export DCGL_REAL_SDL=/tmp/vita/libsdlmini.so DCGL_SERVER=/tmp/vita/server.sh DCGL_SDL64=/usr/lib/libSDL2-2.0.so.0 SDL_VIDEODRIVER=kmsdrm
end() { sleep 1; for p in $(pidof dcgl-server); do kill $p; done; banana-perf ui; }'
case $M in
none) r "$Y
export DCRT_HEADLESS=1 DCRT_AUDIO=0 DCRT_APP0=/tmp/vita/app DCRT_TRACE_LAST=1 $*
timeout -k 3 $T \$R ./dcrt --run \$L \$E > run.log 2>&1; echo \"exit \$?\" >> run.log; cat run.log";;
--bridge) r "$Y
trap end EXIT; banana-perf performance; export DCGL_STATS=1
for a in '1 1' '200 1' '1000 1' '200 0.02' '1000 0.02'; do timeout -k 3 14 python3 lease32.py \$R ./hello32 10 \$a 2>&1 | tail -4; done";;
--screen) r "$Y
trap end EXIT; banana-perf ${PERF:-powersave}
export ALSA_CONFIG_PATH=/usr/lib/banana/yabadabadoo/alsa.conf ALSA_PLUGIN_DIR=\$Y/alsa-lib DCRT_HEADLESS=0 DCRT_APP0=/tmp/vita/app DCRT_SAVE=/tmp/vita/save DCRT_SDL_LIB=/tmp/vita/libdcglshim.so DCRT_GL_FORWARDER=1 DCRT_RING=unsync DCRT_UNIFORM_FS_NEAREST=0 DCRT_STORE_EXIT=0 DCRT_LANG=japanese DCRT_RES_SCALE=0.6667 $*
timeout -k 3 $T python3 lease32.py \$R ./dcrt --run \$L \$E > run.log 2>&1; echo \"exit \$?\" >> run.log; cat run.log";;
esac
