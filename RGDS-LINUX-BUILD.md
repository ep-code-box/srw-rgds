# RG DS / BananaOS ARMSX2 Linux 빌드

이 문서는 Android APK가 아닌 **BananaOS용 ARM64 libretro 코어**에 대한 안내다.
추가 GPU 드라이버 후보와 현재 검증 한계는 [RGDS-GPU-DRIVERS.md](RGDS-GPU-DRIVERS.md)에 정리했다.

2026-12-12 확인 기준:

| 구성 요소 | 빌드 기준 | 비고 |
| --- | --- | --- |
| BananaOS 한국어판 | [v0.7.13](https://github.com/dj5927/BananaLinux/releases/tag/v0.7.13), `4a41158bd5793a825d0364e7680cc6338789f636` | 최신 시험판. 기존 main은 0.5.3.6에 머물러 있음 |
| BananaOS 원본 | [v0.7.0 beta](https://github.com/Bananalinux/BananaLinux/releases/tag/v0.7.0) | 한국어판과 버전 체계가 다름 |
| ARMSX2 | [3.0.3](https://github.com/ARMSX2/ARMSX2/releases/tag/3.0.3), `3df0d59f0d7d6efe66521c7c2b9ff9b10fc96a15` | 최신 정식 릴리스. master의 미출시 변경은 제외 |
| Buildroot | `2026.02.3` | BananaOS가 지정한 버전 유지 |

RG DS는 Cortex-A55 / Mali-G52 대상이다. Release, `armv8.2-a`, Cortex-A55 튜닝,
코어 부분 LTO, GLES, 기본 내부 해상도 1x를 사용한다. Vulkan/Qt/X11/Wayland는
사용하지 않는다. SDL3와 SVG 라이브러리는 소스에 포함된 버전을 정적으로 빌드한다.
ARM64 JIT의 `preserve_most` 호출 규약 때문에 코어는 Clang 18 / LLD로 컴파일한다.
기존 Bootlin GCC 14.3 sysroot와 libstdc++를 재사용해 OS의 ABI를 유지한다.
다른 Buildroot 패키지는 기존 GCC 툴체인을 사용한다.
`DISABLE_ADVANCE_SIMD=OFF`로 x86 multi-ISA 경로를 사용하지 않는다. 이 옵션을
ARM64에서 켜면 LTO 코드가 존재하지 않는 AVX 필드를 참조하며 컴파일에 실패한다.
기본 VU1·IOP 추가 스레드는 Off이며 게임별 설정은 유지한다. 3.0.3에서 바뀐
`VU1ThreadChoice` / `IOPThreadChoice`, `armsx2_vu1_thread` 키를 사용한다.
EE 사이클 스킵이나 정확도 저하 설정은 기본 적용하지 않는다.

## macOS에서 빌드

Docker와 Linux VM이 필요하다. Apple Silicon에서 Bootlin SDK의 x86_64 실행 파일을
실행하기 위해 amd64 Ubuntu 컨테이너를 사용한다. Colima 예:

```sh
colima start --cpu 4 --memory 6 --disk 30 --vm-type vz --vz-rosetta
./tools/build-rgds.sh configure
./tools/build-rgds.sh
```

빌드 로그를 보존하려면:

```sh
set -o pipefail
./tools/build-rgds.sh 2>&1 | tee build-rgds.log
```

작업량은 `RGDS_JOBS=3`이 기본이다. Linux의 대소문자를 구별하는 Docker 볼륨
`rgds-armsx2-work`에 소스 사본, Buildroot, 다운로드, toolchain과 결과를 보관한다.
빌드 컨테이너는 터미널 연결이 끊겨도 계속 실행한다. 진행 상황과 종료 코드는
다음으로 확인한다. 끝난 컨테이너의 로그는 다음 빌드 전까지 남겨 둔다.

```sh
docker logs -f rgds-armsx2-build
docker inspect -f '{{.State.Status}} {{.State.ExitCode}}' rgds-armsx2-build
```

현재 로컬 ARMSX2 수정이 `OVERRIDE_SRCDIR`로 반영된다. 이 경로에서는 패키지의
패치를 중복 적용하지 않는다. C/C++ 소스만 수정했으면 캐시를 활용해 다시 빌드한다:

```sh
./tools/build-rgds.sh libretro-armsx2-rebuild-rgds
```

CMake나 패키지 빌드 옵션을 수정했으면 다시 설정한다:

```sh
./tools/build-rgds.sh libretro-armsx2-reconfigure-rgds
```

빌드 성공 시 `artifacts/armsx2-rgds-core.tar.gz`, `SHA256SUMS`, ELF 확인 결과,
Buildroot 설정을 내보낸다. ARM64 여부와 Vulkan/desktop GL/Qt 의존성을 검사한다.
코어는 미해결 심볼이 있으면 링크 단계에서 실패하도록 구성한다.
번들은 코어와 대응 자원이며, OTA나 전체 펌웨어 이미지가 아니다.
의존 공유 라이브러리는 번들에 포함하지 않는다. ARMSX2 패키지가 활성화된 OS 이미지에는
Buildroot가 함께 설치한다. 기존 OS에 수동으로 넣을 때는 `artifacts/armsx2-needed.txt`의
라이브러리가 기기에 있어야 한다.

## 2026-12-12 검증 결과

Docker 빌드 성공. 24 MiB 코어·자원 번들의 SHA-256:

```text
318b2449a312fc64da17c307fd3dc49070ff83f76fa22468afc072a84bcc73fe
```

- ELF64 / AArch64, Cortex-A55, GLES, ThinLTO를 확인했다.
- 링크 시 미해결 심볼 검사를 통과했고 Vulkan/desktop GL/Qt 의존성 및 빌드 경로 RPATH가 없다.
- ARM64 Linux 로더에서 `dlopen(RTLD_NOW)`에 성공했다. 25개 libretro 진입점,
  API 1, `ARMSX2 3.0.3-rgds` 메타데이터 조회를 통과했다.
- 실행기의 BIOS 누락, 공백 경로, PS2 전달, 기본 옵션, 기존 옵션 보존,
  자원 링크 처리를 임시 디렉터리에서 검증했다.

Apple Silicon의 Colima에서 로딩 검사를 반복할 수 있다:

```sh
./tools/smoke-rgds.sh
```

이 검사는 Buildroot sysroot에서의 코어 로딩 검사다. 기기의 GPU 렌더링이나 게임
부팅·성능 검사를 의미하지 않는다. 상세 결과는 `artifacts/validation.txt`와
`artifacts/smoke-libretro.txt`에 있다.

## Linux 머신에서 직접 빌드

Ubuntu 24.04 x86_64의 의존 패키지는 `tools/Dockerfile.rgds`를 참고한다.
특히 호스트에 `clang-18`, `lld-18`, `llvm-18` 패키지가 필요하다.

```sh
cd BananaLinux
make libretro-armsx2-rgds
```

위 명령은 패키지에 고정한 3.0.3 소스와 RGDS 패치를 사용한다. 로컬 소스를 쓰려면
`BananaLinux/output/rgds/local.mk`에 절대 경로를 지정한다:

```make
LIBRETRO_ARMSX2_OVERRIDE_SRCDIR = /absolute/path/rgds-armsx2/ARMSX2
```

## 기기 통합

전체 OS 이미지를 만들 때 PS2 메뉴와 실행기는 rootfs overlay로 함께 설치된다.
ROM은 `/data/roms/ps2`, 직접 덤프한 BIOS는 `/data/bios/pcsx2/bios`에 둔다.
코어는 `/usr/lib/libretro/armsx2_libretro.so`, 대응 자원은
`/usr/share/armsx2/resources`다. 실행기는 `/data/bios/pcsx2/resources` 링크와
`/data/retroarch/config/ARMSX2/ARMSX2.opt`를 처음에만 만든다.

실기기 실행·FPS·발열은 별도 검증해야 한다. 빌드 성공만으로 게임별 플레이 가능성을
보장하지 않는다. 특히 RG DS 원본 기기의 BananaOS 0.7.0 검증 범위는 원본 릴리스
노트를 확인한다. 이 작업은 기기의 OS 업데이트를 설치하지 않는다.

업데이트 전 로컬 수정 백업은 `backups/2026-12-12/`에 있다. 기존 BananaLinux
`rgds-bananalinux` 브랜치는 남겨 두었고, 최신 작업은 `rgds-v0.7.13` 브랜치에 있다.

## 다음 작업 계획

### 1. PS2 실기기 테스트 (진행 중)

- `./tools/build-rgds.sh rgds`로 PS2 메뉴·실행기·코어를 포함한 0.7.13 SD 이미지와
  업데이트 패키지를 만든다. 결과는 `artifacts/bananaos-ps2/`.
- 업데이트 적용(`update apply`)은 버전을 비교하지 않으므로 공식 0.7.13 위에도 설치된다.
- 시험 게임: 슈퍼로봇대전 Z The Best(SLPS_73270) 한글패치 v79. BIOS는 scph39001.
- 확인 항목: PS2 메뉴 표시, BIOS 인식, 부팅, 맵·전투 FPS, 음성, 발열·장시간 안정성.

### 2. USB 연결로 adb처럼 쓰기 (계획)

현재 커널은 USB 장치(gadget) 기능이 없다. `linux-banana.fragment`에서 OTG는 host 역할만
쓰고 `CONFIG_USB_CONFIGFS`가 꺼져 있다. PC에 연결하면 충전만 된다.
SSH(dropbear, 키 인증)는 이미 있으므로 USB 위에 네트워크만 열면 셸·파일 전송이 된다.

1. 1단계 — USB 네트워크 + SSH (권장, 먼저 구현)
   - 커널: `CONFIG_USB_CONFIGFS`, `CONFIG_USB_CONFIGFS_NCM`(필요 시 `_ECM`),
     DWC3 dual-role에서 peripheral 역할 허용(`CONFIG_USB_DWC3_DUAL_ROLE`과 DTS의 `dr_mode`).
   - 사용자 공간: 케이블 연결(VBUS/역할 전환) 시 configfs로 NCM gadget을 만들고
     `usb0`에 고정 IP(예: 기기 192.168.7.1, PC 192.168.7.2)와 DHCP(busybox udhcpd)를 띄운다.
   - macOS는 CDC-NCM을 드라이버 없이 인식한다. 결과적으로
     `ssh root@192.168.7.1`, `scp`/`rsync`로 롬·로그를 주고받는다.
   - 설정 > 네트워크에 "USB 연결" 토글(기본 꺼짐). 기존 SSH 토글·키 정책을 그대로 따른다.
   - 주의: host 역할(USB 패드·키보드)과의 전환, 충전 중 동작, 잠자기 진입 시 gadget 정리.
2. 2단계 — 실제 `adb` 호환 (선택)
   - Buildroot `android-tools`의 `adbd`를 FunctionFS(`CONFIG_USB_CONFIGFS_F_FS`)로 띄워
     `adb shell`, `adb push/pull`을 지원한다. NCM과 동시에 composite gadget으로 구성 가능.
   - adbd 인증(RSA 키) 없이 열리지 않게 하고, 토글 기본값은 꺼짐.
3. 검토만 — USB 저장장치(mass storage)
   - 카드의 `BANANA`(exFAT) 영역을 PC에 노출하려면 기기에서 먼저 언마운트해야 해서
     게임·메뉴와 동시 사용이 어렵다. 1단계로 대체하고 보류한다.

검증: Mac에 연결 → `usb0` 링크·IP 할당 → SSH 접속 → 3.7GB 롬 `rsync` 전송 속도 측정 →
케이블 분리 후 USB 패드 host 동작 회귀 → 잠자기·복귀 시 gadget 상태 확인.
