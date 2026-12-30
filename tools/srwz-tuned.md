# RG DS용 SRW Z KR 네이티브 테스트

기존 한글판 생성 코드, 오버레이, SDK와 raylib을 그대로 사용한다. tools/srwz-tuned.sh는 SRWZ-native/local/rgds-tuned/src가 없을 때에만 PS2Recomp 런타임 복사본에 패치를 적용한다. 기준은 12월 13일 로컬의 비동기 GS 출력과 텍스처 추적이 추가된 소스다. 원본이 변경되면 패치가 적용되지 않을 수 있다. 기존 작업 폴더에서는 runtime을 직접 수정하고 다시 빌드한다.

```bash
bash tools/srwz-tuned.sh
d=SRWZ-native/local/rgds-tuned
/opt/homebrew/opt/llvm/bin/llvm-strip --strip-debug -o "$d/srwz-tuned" "$d/build/ps2xRuntime/ps2EntryRunner"
clang++ -std=c++20 -O2 -I"$d/runtime/src/lib/gs" tools/test-srwz-regions.cpp -o "$d/test-regions" && "$d/test-regions"
docker build --platform linux/arm64 -t srwz-mesa-test:24.04 - < tools/srwz-mesa.Dockerfile
bash tools/srwz-mesa-test.sh
SRWZ_ENV=SRWZ_PARTIAL_TEX=0 bash tools/srwz-mesa-test.sh
```

12월 13일 Mesa llvmpipe에서 양쪽 모두 2900틱까지 실행했고 한글 타이틀을 확인했다. 비동기 진행 속도가 달라 중간 캡처의 페이드와 장면이 달랐다. 픽셀 일치와 전투 동작은 검증하지 않았다. gpu.log의 48개 구간에서 부분 갱신 1127회, 실제 변환 약 1.38억 텍셀, 동일 요청을 전부 변환할 경우 대비 생략 약 2.17억 텍셀이다. full.log는 47구간이며 요청 수가 다르다.

기기에서는 roms/ports/SRW Z KR (Tuned).sh가 srwz-kr/srwz-tuned를 실행한다. 게임 데이터와 세이브는 기존 경로를 사용한다. srwz-kr/logs/tuned.log와 tuned-previous.log를 확인한다. fps는 게임 버퍼 전환 빈도이고 host는 표시 루프 빈도다. presents는 구간 내 GS 출력 횟수다. patch와 savedK는 부분 갱신 횟수와 절약한 텍셀 수의 천 단위 값이다. latchMaxMs, drawMaxMs, swapMaxMs는 각각 화면 확보, 그리기, 표시 및 속도 조절의 구간별 최대 시간이다. 세 값은 헤드리스 테스트에서 측정되지 않는다.

## Stable

현재 rgds-tuned/runtime에는 Stable 수정까지 포함되어 있다. 새로 빌드하려면 bash tools/srwz-stable.sh를 사용한다. 별도 rgds-stable 디렉터리에 빌드된다. Stable 실행기는 srwz-stable을 사용하고 SRWZ_STABLE_Y=1을 켠다. logs/stable.log에서 normalized 메시지를 확인할 수 있다. 기존 생성 코드의 0x3baad0 진입점은 CMake가 빌드 폴더에 만든 두 파일에만 추가된다.

## 본편 선택 후 단색 화면 수정

Stable 패치에 포함된 srwz_callbacks.py가 SLPS_732.70의 SHA256을 확인한 뒤 4개 표에 있는 진입점 56개를 확인한다. 원본 생성 코드 기준 누락 25개를 보완한다. 여기에는 기존 Stable에서 보완했던 0x3baad0과 본편 선택 시 실패한 0x3bab40이 포함된다. 기기에서 실행할 파일명은 기존과 동일한 srwz-stable이다.

재현 및 검증은 Mesa 이미지가 있는 환경에서 아래 명령을 사용한다. 마지막에 출력된 폴더에서 3300틱과 3700틱 이후의 화면이 시나리오 선택에서 다음 장면으로 진행하는지 직접 비교한다.
```bash
SRWZ_BIN="$PWD/SRWZ-native/local/rgds-tuned/srwz-story" bash tools/srwz-story-test.sh
```
