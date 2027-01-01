#!/bin/bash
# The one Ports entry of the PS2 games ("SRW PS2.sh"). Never part of a release: it must be able to go back from any of them.
# srwz-kr/engine/<N> is a complete set each (launch.sh, srw-engine, ...); the newest that fits the game files is started.
# Files that say how a set is doing: complete (all of it is there), menu (its menu was seen), good.<game> (that game ran),
# try.1, try.2 (starts before the menu was seen), off (not to be used).
cd "$(dirname "$0")/srwz-kr" || exit 1
B=$PWD; mkdir -p logs
# A number far from the others for the lock: BananaOS hands the top screen over as an open file (BANANA_DRM_LEASE_FD), often number 9. Without
# it the menu finds no screen, and BananaOS starts the port again on the wrong one.
exec 200> "${SRW_LOCK:-/tmp/srw-ps2.lock}"; flock -n 200 || exit 0
say() { echo "$(date '+%F %T') $*" >> logs/entry.log; }
[ "$(wc -c < logs/entry.log 2> /dev/null || echo 0)" -lt 100000 ] || mv -f logs/entry.log logs/entry-previous.log
fits() { [ -e "engine/$1/complete" ] && [ -s "engine/$1/launch.sh" ] && [ -s "engine/$1/srw-engine" ] && [ "$(cat "engine/$1/abi" 2> /dev/null)" = "$(cat games/abi 2> /dev/null)" ]; }
all() { ls engine 2> /dev/null | grep -xE '[0-9]+' | sort -rn | while read -r n; do if fits "$n"; then echo "$n"; fi; done; }
sets() { all | while read -r n; do if [ ! -e "engine/$n/off" ]; then echo "$n"; fi; done; }
before() { sets | while read -r m; do if [ "$m" -lt "$1" ]; then echo "$m"; break; fi; done; }
now= blamed=
aside() { [ -n "$(before "$1")" ] && touch "engine/$1/off" && sync && say "set $1 put aside: $2" && now="$now $1"; }
# The older set fails in the same way: then the newer ones are not to blame (no screen, a broken card).
back() { for m in $now; do rm -f "engine/$m/off" "engine/$m"/try.*; say "set $m is used again"; done; }
for round in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do
    n=$(sets | head -n 1); [ -n "$n" ] || n=$(all | head -n 1)   # all of them off: better one of those than none
    [ -n "$n" ] || { say "no engine for these game files"; exit 2; }
    d=engine/$n
    if [ ! -e "$d/menu" ]; then
        if [ -e "$d/try.2" ]; then aside "$n" "its menu never came up" && continue
        elif [ -e "$d/try.1" ]; then touch "$d/try.2"; else touch "$d/try.1"; fi
        sync
    fi
    rm -f logs/last-run
    SRW_SETS="$(all | tr '\n' ' ')" bash "$B/$d/launch.sh" "$B" "$B/$d"; c=$?
    game=$(cat logs/last-run 2> /dev/null)
    say "set $n ${game:-menu} exit $c"
    case $c in
        4) continue ;;                    # another set was chosen, or the menu once more
        0|10|137|143) exit 0 ;;           # the player left
        72) back; exit 72 ;;              # no screen with the older one either: the newer ones are not to blame
        73) exit 73 ;;                    # a game file that does not open: no engine helps there
    esac
    # It broke. The set is to blame if the game ran with the set before it, or if it did not even get as far as a game.
    if [ -n "$game" ]; then
        m=$(before "$n")
        if [ -e "$d/good.$game" ] || [ -z "$m" ] || [ ! -e "engine/$m/good.$game" ]; then
            [ "$game" != "$blamed" ] || back
            exit $c
        fi
        blamed=$game
    elif ls "$d"/good.* > /dev/null 2>&1; then back; exit $c; fi   # it has played games: not the set
    aside "$n" "exit $c in ${game:-the menu}" || { back; exit $c; }
done
