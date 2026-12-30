# RG DS / BananaLinux ARMSX2 로컬 인계

> 2026-12-12 업데이트: 아래는 복원 당시 기록이다. 최신 소스 기준과 빌드 방법은
> [RGDS-LINUX-BUILD.md](RGDS-LINUX-BUILD.md)를 따른다. BananaOS 한국어판 v0.7.13,
> ARMSX2 3.0.3으로 갱신했으며, 아래의 이전 커밋·MTVU 키·중단 지점은 과거 상태다.
> Docker의 Clang/ThinLTO 빌드와 ARM64 동적 로딩/API 검증을 완료했다.
> 결과물은 `artifacts/armsx2-rgds-core.tar.gz`다. 전체 OS 이미지와 실기기 성능은 미검증이다.

목표: Anbernic RG DS(RK3568, Cortex-A55 4코어, Mali-G52, 3GB)에서
한글패치된 PS2 슈퍼로봇대전 시리즈를 플레이할 수 있도록 ARMSX2를 최적화하고
https://github.com/dj5927/BananaLinux 에 통합한다. 특정 작품은 정하지 않았다.
현재 주 대상은 Android APK가 아니라 BananaLinux용 Linux ARM64 libretro 코어다.

## 복원

macOS/Linux 터미널에서 압축을 푼 디렉터리로 이동하고 실행:

```sh
bash restore-local.sh "$HOME/Code/rgds-armsx2"
```

지정한 디렉터리는 새 경로여야 한다. 기존 디렉터리는 덮어쓰지 않는다.
Git과 인터넷 연결이 필요하다. 두 upstream의 아래 커밋을 가져온 뒤 수정 패치를 적용한다.
GitHub push, 포크 생성, 릴리스 업로드는 실행하지 않는다.
복원 후 Codex에서 생성된 `rgds-armsx2` 폴더를 로컬 프로젝트로 연다.

## 저장소와 기준

- ARMSX2: https://github.com/ARMSX2/ARMSX2
  - base: ec011393b185471573a1a03c6c71fba5efcf0f63
  - 로컬 브랜치: rgds-bananalinux
- BananaLinux: https://github.com/dj5927/BananaLinux
  - base: 7b12813ed0212a2095ac20e8f416495a72f98388
  - 로컬 브랜치: rgds-bananalinux
- Buildroot: 2026.02.3
- 기존 빌드 toolchain: Bootlin aarch64 glibc stable 2025.08-1, GCC 14.3.0
  - toolchain SHA256: dfb47eee874eef9e8a7fc042eee4e0a183f444b6bcde6a82fef8f009918389c9

## 작성된 변경 — 아직 완성 빌드 아님

ARMSX2:
- `ARMSX2_RGDS` CMake 옵션: GLES libretro만 허용, Vulkan 끔.
- 해당 구성에서 소스에 포함된 SDL3/plutovg/plutosvg 사용.
  libretro가 입력/오디오/렌더 컨텍스트를 제공하므로 SDL의 장치 backend는 끔.
- 새 config에 MTVU/IOP 추가 스레드 끔, texture_preloading=1.
  libretro의 MTVU 기본값도 전용 빌드에서 disabled로 변경.
- Vulkan 없는 구성에서 초기 renderer가 OpenGL이 되도록 변경.
- 초기 Android 실험 코드/스크립트도 보존했지만 Linux 작업과 분리해서 검토할 것.
  `RGDS-BUILD.md`는 Android 실험에 대한 문서이며 Linux 설치 지침이 아니다.

BananaLinux:
- Buildroot `libretro-armsx2` 패키지, RG DS defconfig 선택.
- ARMSX2 Linux 패치를 패키지에 포함, native resolution/GLES/A55/LTO 빌드 설정.
- ps2 시스템 목록, 코어 선택 항목, `run-ps2` launcher와 ARMSX2.opt 기본값.
- RetroArch를 통해 실행. BananaFront로 잘못 전달하지 않도록 ps2 제외.
- ROM: `/data/roms/ps2`; BIOS: `/data/bios/pcsx2/bios`.
- 자원: `/usr/share/armsx2/resources`에서 BIOS 디렉터리 아래 resources로 연결.
- 저장된 설정 및 per-game 옵션은 유지하는 방향으로 작성함. 실 동작 검증 필요.

## 확인한 사실과 중단 지점

- BananaLinux Mesa 25.0.7은 Panfrost/EGL/GLES이며 Vulkan driver가 없다.
  RetroArch도 --disable-vulkan 구성이다. Vulkan 전용 바이너리를 넣으면 안 된다.
- Linux 의존 라이브러리는 빌드되었으나 ARMSX2의 CMake configure에서
  SDL이 X11/Wayland 미설치를 오류로 처리하여 실패했다.
- `SDL_UNIX_CONSOLE_BUILD=ON`을 source CMake에 추가했다.
  이 인계 묶음은 BananaLinux에 포함된 ARMSX2 patch에도 해당 수정을 반영했다.
- 수정 후 재빌드는 수행되지 않았다. 클라우드 exec 연결이 끊겨 중단됐다.
- Linux 코어 `.so`, APK, OTA 완성 결과물은 없다.
- Android 설정 관련 JVM 테스트만 26개 통과. Linux core/launcher/성능 검증을
  의미하지 않는다. 원본 XML 보고서는 evidence/android-config-tests에 보존한다.
- 실기기, BIOS, 게임 이미지, FPS 측정 결과는 없다. 성능 향상은 미확인이다.
  컴파일 옵션/기본값 변경만으로 슈로대 플레이 가능을 단정하지 말 것.

## 로컬에서 이어 할 일

1. 두 저장소의 diff를 검토하고 Android 실험과 Linux 변경을 구분한다.
2. Linux 빌드 머신/VM/container에서 BananaLinux의 Buildroot prerequisites를 준비한다.
   macOS에서 ARM64 Linux Buildroot를 네이티브 빌드하는 것으로 가정하지 않는다.
3. BananaLinux 디렉터리에서 `make libretro-armsx2-rgds`로 패키지 빌드를 진행한다.
   Makefile이 pinned Buildroot를 받는다. 전체 firmware image 빌드보다 코어부터 검증한다.
4. 로컬 ARMSX2를 직접 사용하려면 `output/rgds/local.mk`에 다음을 설정:
   `LIBRETRO_ARMSX2_OVERRIDE_SRCDIR = /실제/경로/rgds-armsx2/ARMSX2`
   이 경우 Buildroot는 포함 patch를 적용하지 않으며, 이미 수정된 로컬 소스를 사용한다.
   source 변경 후 `make libretro-armsx2-reconfigure-rgds`로 재설정한다.
5. 그 다음 compile/link 오류, ELF ARM64/GLES 의존성, 패키지 설치 경로와
   launcher 설정 보존/BIOS 누락/공백 경로를 테스트한다.
6. RG DS에서 맵, 전투 애니메이션, 음성, 프레임 시간, 발열/장시간 안정성을 비교한다.
   게임 정확도를 낮추는 hack은 실측과 게임별 호환성 확인 후 선택한다.

이번 인계에는 소스 변경과 로그만 포함한다. 대용량 SDK, toolchain, Buildroot build
cache, 게임/BIOS 파일, 인증정보는 포함하지 않는다.
