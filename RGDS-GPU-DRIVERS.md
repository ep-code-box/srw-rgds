# RG DS GPU 드라이버 조사 — 2026-12-12

RG DS의 Mali-G52에서는 Turnip 대신 Panfrost/PanVK를 검토한다.
현재 코어의 빌드 및 API 로딩 성공은 GPU 렌더링이나 최적 드라이버 선정의 검증이 아니다.

## 현재 빌드에서 확인한 구성

- BananaOS 한국어판 v0.7.13은 Mesa 25.0.7의 Panfrost EGL/GLES/GBM을 빌드한다.
- `mesa3d-panfrost.mk`의 `-Dvulkan-drivers=`로 Vulkan 드라이버는 빌드하지 않는다.
- RetroArch도 `--disable-vulkan`이다. 현재 ARMSX2 RGDS 프로필도 Vulkan을 끈다.
- 커널 설정은 `CONFIG_DRM_PANFROST=m`이다. Panthor는 선택하지 않는다.
- G52의 타일러 계층을 분산하는 Mesa 25.2 변경을 이미 25.0.7에 백포트했다.
  해당 패치는 작은 삼각형을 처리하는 비용을 줄이기 위한 것이다. PS2에서의 향상은 미측정이다.

로컬 근거:
`BananaLinux/buildroot/package/mesa3d-panfrost/mesa3d-panfrost.mk`,
`0002-panfrost-spread-the-tiler-hierarchy-levels.patch`,
`BananaLinux/buildroot/package/retroarch/retroarch.mk`,
`BananaLinux/buildroot/board/rgds/linux-banana.fragment`.

## 확인한 추가 후보

| 후보 | RG DS에서의 판단 | 근거 |
| --- | --- | --- |
| Turnip | Adreno용이므로 Mali-G52 대상이 아님 | [Mesa Freedreno/Turnip 문서](https://docs.mesa3d.org/drivers/freedreno.html) |
| 새 Mesa의 Panfrost GLES | 기존 GLES 코어와 비교할 드라이버 후보 | [Mesa Panfrost 문서](https://docs.mesa3d.org/drivers/panfrost.html) |
| 새 Mesa의 PanVK Vulkan | 추가 검증할 가치가 있음. 공식 표는 G52/Bifrost v7의 Vulkan 1.3을 명시 | [지원 표](https://docs.mesa3d.org/drivers/panfrost.html), [Mesa 26.3.0 변경 사항](https://docs.mesa3d.org/relnotes/26.3.0.html) |
| Android용 mali-panvk 배포본 | Android 런타임 및 stock Mali 커널을 대상으로 하므로 BananaOS용 재빌드/통합과 구별해야 함 | [프로젝트 설명](https://github.com/JimVulkan/mali-panvk) |

Mesa 26.3.0 릴리스 노트에는 PanVK v6–7의 Vulkan 1.3 및 관련 확장 추가가 명시돼 있다.
공식 문서는 일부 GPU의 PanVK를 실험적 지원으로 설명하며, 기본 로딩 제한과 커널 버전
조건이 있을 수 있다고 안내한다. G52 지원 표는 해당 RG DS에서의 정상 동작이나 성능을
보장하지 않는다. 기기에서 장치 열거, API·확장·기능 조회 및 실제 렌더링을 확인해야 한다.

## 다음 검증 범위

1. 지금 완성한 GLES 빌드를 비교 기준으로 보존한다.
2. 새 Panfrost의 GLES 경로를 별도 구성으로 빌드하고 같은 게임 장면에서 비교한다.
3. PanVK는 Mesa, Vulkan loader, RetroArch Vulkan/EGL 공존 구성, Vulkan이 활성화된
   별도 ARMSX2 프로필을 함께 준비한다. 현재 `ARMSX2_RGDS` 프로필은 Vulkan을 거부하므로
   그 검증 조건을 명시적으로 재설계해야 한다.
4. 새 Mesa의 호스트 shader/precompile 도구 의존성을 준비한다. 최신 Panfrost 문서는
   빌드 시 LLVM이 필요하며, cross build에서는 도구를 호스트에 먼저 설치하는 방식을 설명한다.
5. RG DS에서 GLES/PanVK의 프레임 시간, CPU/GPU 부하, 그래픽 정확도, 발열을 비교한다.

이번 조사는 후보 확인까지다. Mesa 교체, Vulkan 코어 빌드, 기기 드라이버 설치 또는
성능 비교는 수행하지 않았다. Vulkan이 더 빠르다는 결론도 아직 내리지 않는다.
