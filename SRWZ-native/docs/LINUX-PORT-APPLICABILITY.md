# NFSHP2-R36S 적용 가능성 검토

2026-12-19. 소스 정적 검토 결과이며 RG DS 실행 및 성능 검증은 포함하지 않는다.

## 결론

GLES 최적화 설계 일부는 참고 가능하다. 게임 엔진, 셰이더, 렌더러 전체를 슈로대 런타임에 교체 적용할 수는 없다. NFS는 PS2 게임을 C로 재구현한 3DS 포트 위에 citro3d/citro2d 호환층을 붙였다. 슈로대는 PS2 명령 및 GIF/GS 상태를 처리한다. 입력과 화면 의미가 다르다.

NFS의 r36s/Makefile은 armhf를 기본 대상으로 하고 aarch64는 컴파일되지만 디스크 레코드를 로드하지 못한다고 명시한다. README의 범용 Linux 지원 설명만 보고 ARM64 지원 완료로 판단하면 안 된다.

## 현재 코드와 대조

| 후보 | NFS 소스 | 슈로대 상태와 판단 |
|---|---|---|
| GPU 작업 스레드 | glthread.c | gs_frontend.cpp에 이미 GS 비동기 스레드가 있다. 추가 스레드를 붙일 근거가 없다. 대기·명령 수명 관리 방법만 참고한다. |
| 변경된 텍스처만 업로드 | c3d_gles.c | gs_gpu_backend.cpp에 dirtyRegions와 부분 업로드가 있다. 중복 구현보다 팔레트 변경과 framebuffer alias 때 무효화가 올바른지 검사한다. |
| GL 상태 캐시 | c3d_gles.c의 GLCache | 슈로대도 flush 내부 상태 캐시가 있다. flush 사이 캐시 유지 가능성을 검토하되 외부 GL 호출, presentation, context 전환에서 무효화가 필요하다. |
| 정적 메시 VBO 유지 | c3d_gles.c | 슈로대는 flush마다 glBufferData로 변환된 화면 좌표를 전송한다. 안정된 메시 식별자가 없어 NFS 캐시를 직접 쓸 수 없다. 스트리밍 버퍼 재사용은 별도로 실험 가능하다. |
| 인스턴싱 | c3d_gles.c의 grouped draws | NFS의 동일 지형 메시·재질에 맞춘 구현이다. 슈로대의 투명 스프라이트 및 그리기 순서에 일반 적용하면 안 된다. 불투명 동일 메시를 입증한 경우에 한정한다. |
| 셰이더 바이너리 캐시 | c3d_gles.c | 시작·첫 셰이더 컴파일 지연 개선 후보다. 드라이버와 소스 버전별 식별 및 실패 시 재컴파일이 필요하다. 지속 FPS나 색상 수정 효과는 미확인이다. |
| 2D 배치 | c2d_gles.c | 같은 텍스처·블렌딩·클리핑의 연속 명령 배치는 참고 가능하다. GS 상태 및 framebuffer 읽기 의존성을 보존해야 한다. |
| NFS 셰이더와 좌표 변환 | c3d_shaders.h | PICA200, NFS uniform과 텍스처 포맷에 특화되어 직접 적용 불가다. PS2 CLUT/TFX/알파/필드 문제는 별도 수정해야 한다. |

## 정확성 우선 점검

정정 — PMODE=0x66은 EN1=0, EN2=1로 두 번째 회로만 켠다. 앞선 두 회로 활성화 추정은 잘못됐다. gs_gpu_backend.cpp의 present는 실제로 두 회로가 켜졌거나 필드 모드일 때 presentReadback으로 전환한다. 또한 headless 또는 PS2X_GS_DUMP 사용 시 표시를 강제로 readback으로 전환하므로 Docker 캡처만으로 실기기 표시 경로를 검증할 수 없다.

글자까지 흔들리면 DISPLAY/DISPFB, XYOFFSET, SMODE2와 필드 선택을 우선 비교한다. 색상은 CLUT, TEXA, TFX/TCC, 알파 범위 및 framebuffer 재사용을 구분해 검사한다. 기준은 원본 PS2 또는 검증된 에뮬레이터의 동일 장면이다. 이전 빌드끼리 캡처가 같은 것만으로 게임 정확성을 입증할 수 없다.

현재 판단은 화면 출력·텍스처 의미를 먼저 고친 뒤 GL 전송·캐시 최적화를 적용하는 것이다. 이 검토에서 실행 코드는 변경하지 않았다.

## 확인한 원문

- https://github.com/manuelpllull/NFSHP2-R36S/blob/master/docs/R36S_PORT.md
- https://github.com/manuelpllull/NFSHP2-R36S/blob/master/r36s/Makefile
- https://github.com/manuelpllull/NFSHP2-R36S/blob/master/r36s/compat/src/c3d_gles.c
- https://github.com/manuelpllull/NFSHP2-R36S/blob/master/r36s/compat/src/glthread.c
- https://github.com/manuelpllull/NFSHP2-R36S/blob/master/r36s/compat/src/c2d_gles.c

참고 소스는 local/reference-nfshp2에 저장했다. 외부 소스는 master에서 읽은 시점의 파일이며 재현 가능한 커밋 고정은 하지 않았다.
