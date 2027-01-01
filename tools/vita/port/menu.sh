#!/bin/sh
# The Ports entry of all the installed Vita games: installs what was put into install/ (setup.py), asks which game to
# play (pick), then plays it (play.sh). What they say is in menu.log and setup.log.
# A newer release of all this is looked for behind it (update.py, update.log): asked about at the next start, or offered by pick
# as soon as it is known. A file update/off turns that off.
{   # read to the end before it begins: an update puts another menu.sh here
cd "$(dirname "$0")" || exit 1
B=$PWD; A=/tmp/srw-vita-pick; T=/tmp/srw-vita-text; N=/tmp/srw-vita-new; rm -f "$A" "$T" "$N"
L=menu.log
screen() {   # also on a card that can no longer be written to
  (true >> "$L") 2> /dev/null || L=/dev/null
  LD_PRELOAD=/usr/lib/banana/banana-leaseshim.so SDL_VIDEODRIVER=kmsdrm ./pick "$@" >> "$L" 2>&1
}
games() { ls games/*/eboot.elf > /dev/null 2>&1; }
newer() { [ -f VERSION ] && [ ! -e update/off ] && [ -s update/version ] && grep -qF "지금 $(cat VERSION) →" update/ask 2> /dev/null; }   # the answer given to this version
finish() {   # does not come back if there is another menu to start
  python3 update.py --finish >> update.log 2>&1; c=$?
  echo "update: finish $c" >> menu.log
  [ ! -d update/ready ] && exec sh "$B/menu.sh"
  printf '업데이트를 마치지 못했습니다\n카드에 쓸 수 없습니다. 빈 공간을 확인하고 기기를 껐다 켜 주세요.\nsrw-vita/update.log에 이유가 있습니다.' > "$T"
  screen --tell "$T"
}
update() {
  newer || return
  V=$(cat update/version)   # a check may put another one there meanwhile
  screen --ask update/ask 업데이트; c=$?
  [ $c = 1 ] && printf %s "$V" > update/later   # not asked again about this one; pick still offers it
  [ $c = 0 ] || return
  banana-perf performance
  python3 update.py 2>> update.log | screen --show; c=$?
  banana-perf ui; echo "update: exit $c" >> menu.log
  [ -d update/ready ] || return
  if [ $c = 3 ]; then mv update/ready update/old && rm -rf update/old; return; fi   # stopped at the last moment
  finish
}
true > menu.log; true > update.log   # not ":", which ends the script where it cannot write
mkdir -p install games
rm -rf work update/new update/old update/part   # of an install or an update that was cut off
[ -d update/ready ] && finish
if newer; then
  cp update/version "$N"
  games && cmp -s update/version update/later || update   # without a game there is no list to offer it
fi
if [ -f VERSION ] && [ ! -e update/off ]; then nice -n 10 python3 update.py --check "$N" < /dev/null > /dev/null 2>> update.log & fi
told=
if [ -n "$(find install games/*/eboot.elf.old -type f ! -path 'install/done/*' ! -name '.*' ! -name 'README*' 2>/dev/null | head -n 1)" ]; then
  python3 setup.py --look "$T" > setup.log 2>&1; c=$?
  echo "look: exit $c" >> menu.log
  case $c in
  0) rm -f install/.told; told=1
    if screen --ask "$T"; then
      banana-perf performance
      python3 setup.py 2>> setup.log | screen --show; c=$?
      banana-perf ui; echo "install: exit $c" >> menu.log
      [ $c = 3 ] && exit 0   # the player stopped it
    fi ;;
  3) rm -f install/.told ;;
  4) if ! games || ! cmp -s "$T" install/.told; then   # with a game to play, each thing is told once
      screen --tell "$T" && cp "$T" install/.told; told=1
    fi ;;
  *) printf '설치 파일을 확인하지 못했습니다\nsrw-vita/setup.log에 이유가 있습니다.\n\ninstall 폴더의 파일을 하나씩 빼 보면 어느 파일 때문인지 알 수 있습니다.\n' > "$T"
    screen --tell "$T"; told=1 ;;
  esac
fi
if ! games; then
  [ -n "$told" ] && exit 0
  if [ -f vitaunpack ]; then W='· 게임 패키지 (.pkg)와 그 라이선스 (work.bin)
· 업데이트 (.pkg)'; else W='· 컴퓨터의 Vita3K로 푼 게임 (zip, 7z, 폴더)'; fi
  cat > "$T" <<END
설치된 게임이 없습니다
SD 카드의 roms/ports/srw-vita/install 폴더에 넣고 다시 켜 주세요.

$W
· 한글 패치 (받은 zip 그대로)

시옥편과 천옥편의 한글 패치는 업데이트 1.02가 있어야 합니다.
자세한 방법은 srw-vita 폴더의 README.txt에 있습니다.
END
  screen --tell "$T"; exit 0
fi
while :; do
  newer || rm -f "$N"
  screen "$B" "$A" "$N"; c=$?
  echo "pick: exit $c" >> menu.log
  [ $c = 3 ] || break
  update
done
[ $c = 0 ] && read -r I < "$A" && [ -n "$I" ] || exit 0
exec sh "$B/play.sh" "$I"
}
