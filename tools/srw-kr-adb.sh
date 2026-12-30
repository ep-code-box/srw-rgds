#!/bin/bash
# 다운로드 폴더의 원본에 한글패치를 적용해 RG DS(안드로이드)의 SD 카드로 보낸다.
#   bash tools/srw-kr-adb.sh <adb 번호> [게임 ...]     게임: alpha3 alpha2 ogs oggaiden impact (없으면 전부)
# 한 편씩 만들고, 보내고, 기기에서 SHA-256을 다시 잰 뒤 PC의 사본을 지운다. 끊기면 다시 실행한다(이어서 보낸다).
# SRW_DEST=<기기 폴더>로 받는 곳을 바꾼다. 기본값은 SD 카드의 roms/ps2.
set -uo pipefail
ser=${1:?adb 번호가 필요하다: adb devices}; shift; W=$HOME/Downloads; T=$(cd "$(dirname "$0")/.." && pwd)/.kr-tmp
sh_() { adb -s "$ser" shell -n "$@"; }
model=$(sh_ 'getprop ro.product.model; getprop ro.product.vendor.model' | tr -d '\r' | tr '\n' ' '); case "$model" in *RG*DS*|*RGDS*) ;; *) echo "RG DS가 아니다: '$model'. 보내지 않는다."; exit 1;; esac
R=${SRW_DEST:-$(sh_ 'for d in /storage/*/roms/ps2; do [ -d "$d" ] && echo "$d"; done' | tr -d '\r' | grep -v '/emulated/' | head -1)}
[ -n "$R" ] || { echo "SD 카드의 roms/ps2를 못 찾았다. SRW_DEST로 알려 준다."; exit 1; }
echo "$model -> $R"; mkdir -p "$T"; trap 'rm -rf "$T"' EXIT; fail=0
size() { sh_ "stat -c %s '$1' 2>/dev/null || echo 0" | tr -d '\r'; }
go() { # 이름 원본 패치 기기파일 [결과 sha256]
  local src="$W/$2" patch="$3" out="$T/$1.iso" n h try=0 want got
  [ "$(size "$R/$4")" -gt 0 ] && { echo "$1: 이미 있다"; return 0; }
  case "$src" in *.zip) unzip -p "$src" > "$T/$1.src" || return 1; src="$T/$1.src";; esac
  xdelta3 -d -f -B 2147483648 -s "$src" "$patch" "$out" || { echo "$1: 패치가 원본과 맞지 않는다"; rm -f "$out" "$T/$1.src"; return 1; }
  rm -f "$T/$1.src"; want=$(shasum -a 256 "$out" | cut -d' ' -f1); n=$(stat -f %z "$out")
  [ -z "${5:-}" ] || [ "$want" = "$5" ] || { echo "$1: 만든 파일이 기록과 다르다"; return 1; }
  while h=$(size "$R/$4.part"); [ "${h:-0}" -lt "$n" ] && [ $try -lt 10 ]; do
    tail -c +$((${h:-0}+1)) "$out" | adb -s "$ser" shell -T "cat >> '$R/$4.part'"; try=$((try+1)); done
  got=$(sh_ "sync; sha256sum '$R/$4.part'" | cut -d' ' -f1)
  if [ "$got" = "$want" ]; then sh_ "mv '$R/$4.part' '$R/$4'" && rm -f "$out" && echo "$1: 전송 확인됨 ($n바이트)"
  else echo "$1: 받은 파일이 다르다. 다시 실행하면 처음부터 보낸다"; [ "${h:-0}" -ge "$n" ] && sh_ "rm -f '$R/$4.part'"; rm -f "$out"; return 1; fi; }
for g in ${@:-alpha3 alpha2 ogs oggaiden impact}; do case $g in
  alpha3) go alpha3 "Dai-3-Ji Super Robot Taisen Alpha - Shuuen no Ginga e (Japan).zip" "$W/srw3a-ko-v1.0.4/srw3a-ko-v1.0.4.xdelta" "슈퍼로봇대전 알파 3차 한글.iso" c2beefd5b2114a703ff67d8d1743da8ac4af02110255e6a4304e252a88137edb;;
  alpha2) go alpha2 "Dai-2-Ji Super Robot Taisen Alpha (Japan).iso" "$W/srw2a-ko-v1.5.3/srw2a-ko-v1.5.3.xdelta" "슈퍼로봇대전 알파 2차 한글.iso" 639d9bc4a99efdb1079662ad02c3695535d73b5d2f1aeb68522586a6416a6008;;
  ogs) bsdtar -xOf "$W/OGs-v1.4.3s1.7z" OGs-v1.4.3s1/srwogs-v1.4.3s1.xdelta > "$T/ogs.xdelta"
       go ogs "Super Robot Taisen OG - Original Generations (Japan Korea).zip" "$T/ogs.xdelta" "슈퍼로봇대전 OGs 한글.iso";;
  oggaiden) go oggaiden "Super Robot Taisen OG Gaiden (Japan Korea).zip" "$W/srwogg-ko-v1.1/srwogg-ko-v1.1.xdelta" "슈퍼로봇대전 OG 외전 한글.iso";;
  impact) go impact "Super Robot Taisen Impact (Japan Asia).zip" "$W/srwimpact-ko-v1.2/srwimpact-ko-v1.2.xdelta" "슈퍼로봇대전 임팩트 한글.iso";;
  *) echo "모르는 게임: $g"; false;; esac || fail=1; done
exit $fail
