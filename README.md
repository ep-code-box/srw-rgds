# srw-rgds

슈퍼로봇대전을 Anbernic RG DS(RK3568, Mali-G52)에서 실행하기 위한 프로그램과 빌드 스크립트입니다.

| | 게임 | 받기 |
|---|---|---|
| PS Vita판 | 제3차 슈퍼로봇대전 Z 시옥편·연옥편·천옥편 | [릴리스](https://github.com/ep-code-box/srw-rgds/releases)에서 받아 바로 설치 |
| PS2판 | Z, 알파 2차·3차, OGs, OG 외전, 임팩트 | 엔진은 [릴리스](https://github.com/ep-code-box/srw-rgds/releases)에 있음(`ps2-`로 시작). 게임 파일은 직접 변환해야 함 |

## PS Vita판

RG DS + BananaOS 전용입니다. 카드의 `roms/ports`에 묶음을 풀고, PC의 [Vita3K](https://vita3k.org)로 암호를 푼 자신의 게임과 한글 패치 zip을 `srw-vita/install` 폴더에 넣으면 기기가 설치합니다. 순서는 [설명서](tools/vita/port/README.txt)에 있습니다.

- 절전 모드에서 지도와 대화는 대부분 60프레임, 전투 연출은 게임이 정한 대로 30프레임 안팎
- L2로 화면 확대(비타 화소 그대로), R2+왼쪽 스틱으로 이동
- 위아래 남는 곳에 비타 모양 테두리(끌 수 있음), 스크린샷, 녹화, 세이브 백업

게임 파일, 라이선스, 한글 패치와 게임의 암호를 푸는 프로그램은 들어 있지 않습니다.

## PS2판

PS2 게임을 네이티브로 변환해 실행하는 빌드 스크립트와 패치입니다.

**게임 파일, BIOS, 게임에서 변환한 코드는 들어 있지 않습니다.** 자신이 가진 디스크 이미지에서 직접 변환하고 빌드해야 합니다. 릴리스에는 여섯 게임이 같이 쓰는 엔진만 있고, 이것만으로는 게임이 실행되지 않습니다. 기기에서는 게임 고르기 화면의 X로 엔진을 업데이트합니다.

- `tools/` 빌드 스크립트와 런타임 패치 (`tools/vita/`는 PS Vita판)
- `SRW-PORTS.md` 게임별 상태와 고친 것, `SRWZ-RGDS.md`·`RGDS-*.md` 기기와 빌드 메모
- `SRWZ-native/` 게임별 설정(`config/`)과 변환 도구(`tools/`). SloppyWyn의 저장소에 RG DS용 수정을 더한 것으로, 원래 이력도 함께 들어 있습니다. 따로 있던 `SRWZ-native-rgds` 저장소를 합쳤습니다.

## 아직 안 되는 것

PS2판은 이 저장소만 받아서 한 번에 빌드되지는 않습니다. 기기용 sysroot, 런타임 바탕 소스, 한글판 정리본처럼 작성자 컴퓨터에서 만든 중간 재료가 필요하고, 그것을 처음부터 만드는 스크립트는 아직 없습니다. 지금은 참고 자료로 보아 주세요.

## 바탕이 된 것

- [ran-j/PS2Recomp](https://github.com/ran-j/PS2Recomp) (GPL-3.0): PS2 코드를 C++로 바꾸는 변환기와 런타임
- [SloppyWyn/SRWZ-native](https://github.com/SloppyWyn/SRWZ-native): 슈퍼로봇대전 Z의 Windows 네이티브 포트
- [ARMSX2](https://github.com/ARMSX2/ARMSX2) / PCSX2: VU1 재컴파일러
- [AeolusUX/dragonscrown-r36s](https://github.com/AeolusUX/dragonscrown-r36s) (GPL-3.0): PS Vita판 실행기
- [Vita3K](https://github.com/Vita3K/Vita3K) (GPL-2.0 이상): PS Vita판의 셰이더 변환
- [FFmpeg](https://ffmpeg.org) (LGPL-2.1 이상): PS Vita판의 영상

패치는 원본을 따라 GPL-3.0입니다(`LICENSE`).
