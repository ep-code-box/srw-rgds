# srw-rgds

PS2 슈퍼로봇대전(Z, 알파 2차·3차, OGs, OG 외전, 임팩트)을 Anbernic RG DS(RK3568, Mali-G52)에서 네이티브로 실행하기 위한 빌드 스크립트와 패치입니다.

**게임 파일, BIOS, 게임에서 변환한 코드, 실행 파일은 들어 있지 않습니다.** 자신이 가진 디스크 이미지에서 직접 변환하고 빌드해야 합니다.

- `tools/` 빌드 스크립트와 런타임 패치
- `SRW-PORTS.md` 게임별 상태와 고친 것, `SRWZ-RGDS.md`·`RGDS-*.md` 기기와 빌드 메모
- `SRWZ-native/` 게임별 설정(`config/`)과 변환 도구(`tools/`). SloppyWyn의 저장소에 RG DS용 수정을 더한 것으로, 원래 이력도 함께 들어 있습니다. 따로 있던 `SRWZ-native-rgds` 저장소를 합쳤습니다.

## 아직 안 되는 것

이 저장소만 받아서 한 번에 빌드되지는 않습니다. 기기용 sysroot, 런타임 바탕 소스, 한글판 정리본처럼 작성자 컴퓨터에서 만든 중간 재료가 필요하고, 그것을 처음부터 만드는 스크립트는 아직 없습니다. 지금은 참고 자료로 보아 주세요.

## 바탕이 된 것

- [ran-j/PS2Recomp](https://github.com/ran-j/PS2Recomp) (GPL-3.0): PS2 코드를 C++로 바꾸는 변환기와 런타임
- [SloppyWyn/SRWZ-native](https://github.com/SloppyWyn/SRWZ-native): 슈퍼로봇대전 Z의 Windows 네이티브 포트
- [ARMSX2](https://github.com/ARMSX2/ARMSX2) / PCSX2: VU1 재컴파일러

패치는 원본을 따라 GPL-3.0입니다(`LICENSE`).
