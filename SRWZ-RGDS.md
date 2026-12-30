# 슈퍼로봇대전 Z The Best 한글판 · RG DS

BananaOS 0.7.13의 Ports 메뉴에서 실행하는 개인용 시험판이다. OS 이미지와 ARMSX2 설치 파일에는 게임을 포함하지 않는다.

## 설치와 실행

- 준비된 폴더는 `SRWZ-native/local/best-kr/sd/roms/ports/`이다.
- SD 카드의 `roms/ports/`에 `SRW Z KR.sh`와 `srwz-kr/` 및 `SRW Z KR (CPU).sh`를 함께 넣는다. 기존 Ports 폴더는 유지한다.
- ISO 섹터 읽기와 파일 경로 읽기를 모두 지원하도록 ISO와 풀어 놓은 파일을 함께 쓴다. 7GB 이상의 여유 공간을 권장한다.
- BananaOS의 Ports에서 **SRW Z KR**을 실행한다. PS2 BIOS는 필요 없다. 저장 데이터가 생기면 `srwz-kr/disc/mc0` 폴더를 유지한다.
- 진단 로그는 `srwz-kr/logs/last.log`에 있다. 로그는 직전 실행 한 번까지 보존한다.
- 아카이브를 공개하거나 Git에 게임 파일과 생성 코드, 바이너리를 올리지 않는다.

## 빌드 기록

기준은 SRWZ-native d45c45e, PS2Recomp c32b589, raylib 5.5와 BananaOS용 Buildroot GCC 14.3 sysroot다. 호스트는 Apple Silicon, Python 3.12, xdelta3, CMake, Ninja, Homebrew LLVM, NDK의 ld.lld를 사용한다. Linux용 glibc를 링크한다.

`bash tools/srwz-prepare.sh "원본 ISO 경로" "한글패치 경로"`로 현재 워크스페이스에서 재생성한다. 최초 실행 시 패치된 부팅 ELF의 해시를 확인한다. 기존 local/best-kr/game 폴더가 있으면 재사용한다. 빌드 출력은 -O2, Cortex-A55 튜닝이다.

`bash tools/srwz-smoke.sh`는 도커의 BananaOS 라이브러리로 AArch64 프로그램을 화면 없이 실행한다. 실기기 성능과 버튼 매핑은 별도 확인이 필요하다. 기본 실행은 GLES GPU 렌더링을 요청하고 초기화 실패 시 CPU로 전환한다. CPU 비교용 실행 메뉴도 있다. raylib는 DRM과 GLES를 통해 화면을 출력한다. VU1은 인터프리터를 사용한다. FFmpeg가 없어 MPEG 장면을 건너뛴다. 전체 진행, 전투, 저장, 사운드는 검증되지 않았다.

## 실행 확인

AArch64 Linux 헤드리스 실행에서 START를 가상 패드로 두 번 입력해 2,850번째 VBlank에 한글 시나리오 선택 화면을 확인했다. 테스트는 2,900번째 VBlank에서 종료를 요청했다. 증거 파일은 `SRWZ-native/local/proof/scenario.png`와 `scenario.log`에 있다. 3배속 실험에서는 화면 출력 초기화가 지연되어 기본 속도에서만 확인했다.
