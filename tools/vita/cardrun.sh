#!/bin/sh
# Starts a game installed on the card (install.py) as the menu does, for a test:
#   tools/vita/cardrun.sh <game ID> <folder for the results> <seconds> <frames,comma> [NAME=value ...]
# Leaves run.log and all.png (the frames side by side) in the folder. DCRT_AUTOPRESS=8:circle,... presses buttons.
case "${1:-}" in [A-Z][A-Z][A-Z][A-Z][0-9][0-9][0-9][0-9][0-9]) ;; *) echo 'the first word is the game ID, like PCSG00495'; exit 1;; esac
[ $# -ge 4 ] || { echo 'usage: cardrun.sh <game ID> <folder> <seconds> <frames,comma> [NAME=value ...]'; exit 1; }
case "$3" in '' | *[!0-9]*) echo "no number of seconds: $3"; exit 1;; esac
case "$4" in *[!0-9,]*) echo "no frame numbers: $4"; exit 1;; esac
I=$1; S=$2; L=run.log; T=$3; F=$4; shift 4; mkdir -p "$S"; G=/data/roms/ports/srw-vita/games/$I
r() { ssh -i "$HOME/.ssh/rgds_ed25519" -o ConnectTimeout=8 -o BatchMode=yes root@192.168.29.226 "$@"; }
r "[ -d $G/app ]" || { echo "$I is not installed on the card"; exit 1; }
if r 'ps | grep -E "srw|retroarch|peel|d[.]sh|ld-linux-armhf|dcgl-server|xnew" | grep -v grep'; then echo 'the device is in use'; exit 1; fi
r 'cat > /data/roms/ports/srw-vita/lease32.py' < "$(dirname "$0")/lease32.py"   # borrows the screen when the menu is not the one starting it
# The player's saves are not written to: the test has a copy of them in memory.
r "rm -rf /tmp/cardrun-save; cp -r $G/save /tmp/cardrun-save" || exit 1
{ echo "export DCRT_PERF_SECONDS=1 DCRT_DUMP_FRAMES=$F DCRT_SAVE=/tmp/cardrun-save"; for v in "$@"; do printf "export %s='%s'\n" "${v%%=*}" "$(printf %s "${v#*=}" | sed "s/'/'\\\\''/g")"; done; } | r 'cat > /tmp/cardrun-settings.sh' || exit 1
r "cd /data/roms/ports; rm -f $G/run.log $G/cache/frame*.ppm; export PLAY_SETTINGS=/tmp/cardrun-settings.sh; sh srw-vita/play.sh $I & own=\$!; sleep $T
# Only what this test started is stopped: by name it once took the display server of the game the player had just opened.
under() { for k in \$(sed -n 's/^PPid:[^0-9]*//p;s/^Pid:[^0-9]*/=/p' /proc/[0-9]*/status 2>/dev/null | tr '\n' ' ' | sed 's/ =/\n=/g' | sed -n \"s/^=\([0-9]*\) \$1 *\$/\1/p\"); do echo \$k; under \$k; done; }
all=\$(under \$own); for p in \$all; do grep -q ld-linux-armhf /proc/\$p/cmdline 2>/dev/null && kill \$p; done; sleep 3
for p in \$all; do [ -d /proc/\$p ] && kill -9 \$p; done 2>/dev/null
pidof ld-linux-armhf.so.3 > /dev/null || banana-perf ui; rm -rf /tmp/cardrun-settings.sh /tmp/cardrun-save"
cd "$S" || exit 1; rm -f frame*.ppm all.png
r "cat $G/run.log" > $L || { echo 'the game did not start'; exit 1; }
r "cd $G/cache && tar -cf - frame*.ppm && rm -f frame*.ppm" | tar -xf -
n=0; for f in $(echo $F | tr , ' '); do [ -f frame$f.ppm ] && ffmpeg -v error -y -i frame$f.ppm -vf scale=640:-1 s$n.png && n=$((n+1)); done
ffmpeg -v error -y -i s%d.png -vf tile=2x$(((n+1)/2)) -frames:v 1 all.png; rm -f s[0-9]*.png frame*.ppm
grep -E 'perf (summary|fps|frame|per|hitches|from)|film:|exit|fault [^s]|did not|read while|encrypted|could not|sound made' $L | cut -c1-200 | head -60
