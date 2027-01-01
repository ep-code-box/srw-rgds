#!/usr/bin/env bash
# Puts a set of the engine, the game files and the Ports entry on a device: tools/srw-ps2/install.sh <ssh target> <N> [game...]
# ONLY_GAMES=1: nothing but the game files; NO_ENTRY=1: all but the Ports entry.
# The programs, saves and settings that are there stay as they are. Files go in under another name first; the entry goes last.
set -euo pipefail
to=${1:?ssh target}; N=${2:?number}; shift 2; cd "$(dirname "$0")/../.."; L=$PWD/SRWZ-native/local S=$L/engine/sets/$N T=$PWD/tools/srw-ps2
[ -f "$S/srw-engine" ] || { echo "no set $N: tools/srw-ps2/pack.sh $N"; exit 1; }
sh_() { ssh -i "$HOME/.ssh/rgds_ed25519" -o BatchMode=yes -o ConnectTimeout=8 "$to" "$@"; }
B=/data/roms/ports/srwz-kr
sh_ '[ ! -f /run/banana/game.pid ] && ! pidof srw-engine ld-linux-armhf.so.3 dcgl-server' > /dev/null < /dev/null || { echo "a game is running there"; exit 1; }
put() { # put <file> <place>: only where it differs
    local m; m=$(md5 -q "$1")
    [ "$(sh_ "md5sum '$2' 2> /dev/null" < /dev/null | cut -c1-32)" != "$m" ] || { echo "same  $2"; return 0; }
    gzip -1c "$1" | sh_ "mkdir -p '$(dirname "$2")' && gzip -dc > '$2.part' && [ \$(md5sum '$2.part' | cut -c1-32) = $m ] && chmod 755 '$2.part' && mv -f '$2.part' '$2' && sync"
    echo "sent  $2"
}
[ $# -gt 0 ] || set -- srw-impact srw-alpha2 srw-alpha3 srw-ogs srw-ogg srwz-display
for g in "$@"; do
    case $g in srwz-display) f=$L/rgds-display-pgo/srwz-display.so ;; *) f=$L/${g#srw-}/$g.so ;; esac
    put "$f" "$B/games/$g.so"
done
[ -z "${ONLY_GAMES:-}" ] || exit 0
sh_ "[ -s $B/games.txt ] || { mkdir -p $B && cat > $B/games.txt; }" < "$T/games.txt"
# Settings that name places in a game's code belong to the game file, not to the engine.
grep -hE '^PS2X_GREY_STORE=' "$PWD/SRWZ-native/config/srwz-settings.txt" | sh_ "cat > $B/games/srwz-display.conf"
sh_ "echo $(cat "$S/abi") > $B/games/abi" < /dev/null
sh_ "[ ! -e $B/engine/$N/complete ] || { rm -f $B/engine/$N/complete; sync; }; cd $B/engine/$N 2> /dev/null || exit 0; rm -f off menu try.1 try.2 good.*" < /dev/null
(cd "$S" && find . -type f) | sed 's|^\./||' | while read -r f; do put "$S/$f" "$B/engine/$N/$f"; done
sh_ "touch $B/engine/$N/complete && sync" < /dev/null
if [ -z "${NO_ENTRY:-}" ]; then
    # The entry from before the split is kept once: it still starts the programs from before.
    sh_ "cd /data/roms/ports; [ ! -f 'SRW PS2.sh' ] || [ -e srwz-kr/entry-before-split.sh ] || grep -q 'engine/' 'SRW PS2.sh' || cp 'SRW PS2.sh' srwz-kr/entry-before-split.sh" < /dev/null
    put "$T/entry.sh" "/data/roms/ports/SRW PS2.sh"
fi
sh_ "ls -la $B/games $B/engine/$N; df -h /data | tail -1" < /dev/null
