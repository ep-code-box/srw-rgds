#!/bin/sh
# The Ports entry of all the installed Vita games: asks which one, then plays it (play.sh). What it says is in menu.log.
cd "$(dirname "$0")" || exit 1
B=$PWD; A=/tmp/srw-vita-pick; rm -f "$A"
LD_PRELOAD=/usr/lib/banana/banana-leaseshim.so SDL_VIDEODRIVER=kmsdrm ./pick "$B" "$A" > menu.log 2>&1; c=$?
echo "pick: exit $c" >> menu.log
[ $c = 0 ] && read -r I < "$A" && [ -n "$I" ] || exit 0
exec sh "$B/play.sh" "$I"
