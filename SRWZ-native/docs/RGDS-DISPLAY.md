# RG DS용 SRW Z KR Display 실행 구조

## 멈춤과 속도 저하를 구분하는 기준

기존 실기기 실패 로그에는 주인공 확정 후 0x1765f8에서 0x757740으로 향하는 간접 호출이 누락됐다. 34초 이후 호스트 화면 갱신은 계속됐으나 게임 화면 교체는 멈췄다. 수정한 오버레이의 주소 등록을 매번 빌드할 때 검사한다. 스테이지마다 같은 주소에 다른 코드가 올라오므로 주소를 모든 스테이지에서 공통 처리하지 않는다.

화면이 천천히 바뀌는 경우에는 게임 화면 교체 횟수, VBlank, 기기 표시 주기, VU1 소요 시간, GS 작업량을 함께 본다. vuWall에는 GS 대기 시간도 들어간다. host가 60이어도 게임 속도가 정상이라는 뜻은 아니다.

## 실행 경로

1. EE 게임 코드와 오버레이를 AArch64로 컴파일한다. 빌드 시 오버레이 소스 206개와 185개 오버레이에 복구된 추가 진입점 544개를 검사한다. stg_001은 실제 링크할 수정본으로 확인한다.
2. VU1 코드 메모리가 바뀌면 16 KiB 전체를 대조한다. 알려진 7개 이미지의 14,336개 위치를 지원한다. 끝부분의 동일한 0 명령은 한 핸들러를 공유하되 그 연산과 PC 이동은 실행한다. 새로운 코드는 일반 실행기로 보내고 엄격한 회귀 검사에서는 중단한다.
3. 정점 처리 루프의 197~222번, 308~327번 구간을 묶는다. 해당 명령열과 의존성이 일치하고 남은 사이클과 파이프라인 조건을 만족해야 진입한다. 루프 분기와 지연 슬롯은 일반 컴파일 코드로 처리한다. 읽히기 전에 덮이는 현재 MAC 플래그만 생략하고 누적 상태는 남긴다. DIV, CLIP, 같은 사이클의 읽기와 쓰기 순서를 보존한다.
4. 진입 PC 0x828 및 0xbe8에서 완전히 종료된 호출의 결과를 저장한다. 검사용 짧은 키로 후보를 찾은 후 코드 이미지, 절대 사이클을 제외한 VU 상태, 16 KiB 입력 데이터를 전부 일치시킨다. 미처리 쓰기, 분기, 전송이 남아 있거나 호출당 PATH1 전송이 정확히 한 번이 아니면 저장하지 않는다. 재사용 시 실제 전송된 패킷을 다시 제출하고 출력 메모리와 상대 사이클도 반영한다. 화면을 건너뛰거나 이전 프레임을 표시하는 옵션은 쓰지 않는다.
5. 결과 저장소는 4개씩 256묶음이며 필요할 때만 할당한다. 최대 약 38 MiB다. 화면 이동 등으로 입력이 계속 바뀌면 다시 계산한다. 실행 환경 변수 SRWZ_VU_REPLAY=0으로 이 저장소를 끄고 SRWZ_VU_PACKED=0으로 묶음 처리까지 끌 수 있다.
6. IOP 스케줄러는 스레드 목록 변경 때만 순서를 재구성한다. GLES 백엔드는 새 FBO에 처음 그릴 때 뷰포트도 설정하고 팔레트 로드가 없는 경우에만 불필요한 읽기를 생략한다. CPU 합성 작업자는 호출 스레드의 반올림 모드를 따른다.

## 2026-12-22 이후의 실행 경로

기기용 실행기는 위 2~5번의 VU1 경로 대신 libarmvu.so의 재컴파일러를 쓴다(PS2X_VU1_JIT=1). 끄면 위 경로로 돌아간다.

- 스레드: GameThread(EE, IOP, SPU2), VifThread(VIF1, VU1), GsThread(GLES), 화면과 오디오. VIF1로 보내는 체인은 복사본이라 게임이 원본을 다시 써도 된다.
- GIF_STAT에서 VIF 스레드에 의존하는 값은 M3P 하나다. MSKPATH3 명령이 실제로 실행된 뒤에만 그 스레드를 기다린다. 실행되면 로그에 "[vif1] MSKPATH3 used"가 한 번 남는다. 시험한 장면에서는 나오지 않았다.
- PS2X_SLOW_CLOCK=0.25: 밀릴 때 게임 시계를 늦춘다. PS2X_REALTIME_CLOCK=0은 더 느리고 불안정해서 쓰지 않는다.
- 효과가 없어 넣지 않은 것: PS2X_BATCH_TIMING을 16384·65536으로 키우기, 게임이 그리기보다 1~2화면 더 앞서가기.
- GPU 경로 시험에는 PS2X_GS_ASYNC=force가 필요하다. 없으면 결정적 모드에서 CPU 합성으로 되돌아간다. SRWZ_STABLE_Y 보정은 GPU 경로에만 있다.
- 도구는 local/vujit에 있다: ab.sh(설치본과 새 파일의 속도), stream.sh(스레드별 그래픽 명령 비교), gpu.sh(합성 방식별 화면), shake.sh(연속 화면 차이).
- 소리의 시계: 게임 시계에서 버린 시간은 m_iopLostCycles로 IOP와 SPU2에 넘긴다(EeScheduler.cpp). 한 번에 평소 몫의 2배까지만 준다. PS2X_SOUND_REALTIME=0으로 끈다. 소리 장치가 열려 있으면 [perf] 줄에 sound(실제 시간 대비 생성량), stretched, silent가 나온다.
- 소리 품질(2026-12-26에 고침, 설치 여부는 README의 빌드 번호로 확인한다): 끊김(silent)이 0이어도 소리가 나쁠 수 있다. 원인은 셋이었다. (1) IOP가 맡은 시간보다 0.6~0.7% 더 돌고 갚지 않아 소리가 실시간보다 빨리 만들어졌다. runEeCycles가 넘친 만큼 다음에 덜 돈다(SRWZ_IOP_REPAY=0으로 끈다). (2) 출력 버퍼가 한계 근처면 10 ms마다 잘라 붙였다. 이제 여유가 있으면 그대로 내보내고, 모자라거나 넘칠 때만 파형이 가장 잘 맞는 곳으로 한 번 건너뛴다(StereoFrameRing::nextPiece). 그래서 [perf]의 stretched는 조각 100개당 건너뛴 횟수다. (3) 보간이 선형이었다. 하드웨어와 같은 4점 가우시안으로 바꿨다(SRWZ_SPU_LINEAR=1이면 예전 방식). PS2X_SOUND_DUMP=<파일>은 스피커로 나가는 소리를 담고, local/vujit/devsound.sh가 기기에서 그 소리를 받아 온다. 기기에서 맵 40초와 전투 56초를 잰 결과 만든 소리 99~100%, 건너뛴 횟수 0, 끊김 0이다.
- 화면 전환 순서: PMODE, SMODE2, DISPFB, DISPLAY, BGCOLOR를 바꾸면 그 값도 그리기 명령과 같은 대기열로 보낸다(GS::displayRegistersChanged). 게임이 보는 레지스터는 즉시 바뀌지만 그리기는 아직 대기 중일 수 있어서, 표시할 때 현재 값을 쓰면 덜 그린 버퍼가 나온다. 시험은 local/vujit/flick.sh다.
- 그래픽 전송은 도착한 데이터의 줄만 덮인 것으로 센다(GSGpuBackend::UploadImage). 게임은 전투에서 256x128이라고 알리고 절반만 보낸다. 알려 준 크기를 믿으면 메모리 끝을 넘은 페이지가 0번 화면 버퍼로 계산되어 옛 그림이 첫 32줄에 나온다. 시험은 local/vujit/atk.sh와 bands.py다.
- SRWZ_SCALE_Y=2: 렌더 대상은 GS 한 줄에 두 줄을 가진다. 짝수 줄은 원래 그림, 홀수 줄은 반 줄 아래(다른 필드)의 표본이다. GL 호출 밖의 계산은 모두 GS 줄 단위다. 선과 점은 한 줄 두께의 사각형으로 그린다. 기본은 1이다. 2는 Mali-G52에 무거워서 화면 교체가 몇 초씩 밀린다.
- 그래픽 칩 대기 제한(GSGpuBackend::FrameEnd): 게임이 표시 버퍼를 바꿀 때마다 펜스를 넣고, 두 화면을 넘게 밀리면 GsThread가 기다린다. [perf]의 gpuwait가 그 비율이다. 제한이 없으면 게임은 60 fps인데 화면은 멈춘다.
- PS2X_SMOOTH_ROWS=1: 표시할 때 사이 줄을 윤곽 방향으로 보간한다. 448줄로 그린 그림과의 PSNR은 맵에서 27.7에서 30.4 dB로 올랐다. 이웃 한 칸만 보는 방식은 한글의 가는 획을 끊어서 쓰지 않는다.
- 설정 메뉴와 FPS 표시는 ps2_overlay.cpp에 있다. PS2X_OPTIONS_FILE이 있을 때만 동작한다.
- 진단: SRWZ_PRESENT_DUMP=파일은 실제로 표시한 그림을 1/4 크기로 모두 기록한다. SRWZ_PRESENT_FULL=1은 원래 크기, SRWZ_PRESENT_FROM=틱은 시작 시점이다. PS2X_GS_DUMP는 화면을 CPU로 되읽는 다른 경로를 쓰므로 표시 문제를 놓칠 수 있다.
- 다른 함수에 합쳐진 SDK 함수: runtime/srwz_entries.txt에 "주소 묶음파일 stub 런타임함수" 형식으로 적으면 런타임 구현으로 연결된다. 0x133630 sceMcReadFast가 이 문제로 끝나지 않아 저장 파일을 읽지 못했다.
- 시계 확인: 시간만 진행하는 checkpointDue 호출은 짧은 경로로 처리한다. 틱별 해시는 이전과 같다.
- 실기기 속도 측정은 local/vujit/devsnap.sh로 한다. AUDIO=1은 실제 소리 장치를 연다. 2026-12-24의 fa277316f825는 소리를 켜고 맵 평균 59.9·최저 59.7 fps, 전투 평균 59.8·최저 57 fps, 연출 843(명중)은 보인 장수로 평균 55·최저 42다. 같은 장면에서 직전 빌드 74988d0c4e75는 평균 37·최저 19였다.
- 고정 기능 블렌딩: 결과가 같은 블렌딩은 셰이더의 프레임버퍼 읽기 대신 고정 기능과 이중 소스 블렌딩으로 그린다(hwBlendFor). SRWZ_HW_BLEND=0으로 끈다. 영역이 제한된 팔레트 텍스처는 펼친 RGBA 텍스처와 하드웨어 샘플러를 쓴다. SRWZ_NATIVE_REGION=0으로 끈다. 게임이 알파만 지우려고 화면 전체에 그리는 사각형은 알파만 쓴다(clearsAlphaOnly). 같은 전투에서 GPU 사용률이 가장 높은 구간이 93%에서 48%로 내려갔다. 이전 방식과 견준 661장은 차이의 중앙값이 0.43/255다.
- 그리기 비용 분석: local/vujit/fill.sh와 fillcost.py가 그리기 종류별 비용(화면을 덮는 픽셀 수 × Mali 컴파일러의 사이클)을 낸다. 전투의 피크는 설명하지만 맵은 다 설명하지 못한다.
- SPU2 스레드(iop_spu2.cpp의 Spu2::Offload): 소리는 Spu2Thread의 두 번째 모델이 만든다. 레지스터 쓰기와 DMA로 들어온 데이터가 샘플 시각과 함께 그 모델로 간다. GameThread 쪽 모델은 IOP가 볼 수 있는 값(ENDX, ENVX, NAX, VOLX, IRQA, 전송 완료)만 여러 샘플씩 건너뛰며 계산한다. 피치 변조(PMON)를 쓰는 동안만 샘플 단위로 돌아간다. PS2X_SPU2_THREAD=0으로 끈다. local/vujit/spufuzz.sh가 같은 무작위 입력으로 두 방식의 레지스터, 인터럽트, 전송, 상태, 소리를 비교한다. 음성이 AutoDMA 입력 영역이나 잔향 작업 영역을 재생하는 경우는 시험에서 뺐다. 이때는 IOP가 보는 값이 달라질 수 있다.
- 대기 루프 건너뛰기: 게임은 한 화면을 끝내면 0x1404d0에서 0x46FEA8 값이 바뀔 때까지 돈다. 값은 인터럽트로만 바뀌므로 분기 0x1404fc와 0x140524에서 시계를 다음 사건(인터럽트 시각, 타이머와 IOP 처리, 시간 조각 끝)까지 한 번에 옮긴다(EeScheduler::spinCheckpointDue, srwz_entries.txt의 "spin" 줄). 밀리는 기기에서는 이 대기가 느린 게임 시계를 따라 GameThread 시간의 약 15%를 썼다. SRWZ_SPIN_SKIP=0으로 끈다.
- 같은 이미지 건너뛰기(imageStillThere): 게임은 매 화면 같은 텍스처를 같은 자리에 다시 보낸다. 내용이 같고 그 자리가 그대로면 VRAM에 쓰지 않는다. 전투에서는 대부분의 구간에서 90%를 넘고, 장면이 바뀌는 구간은 10% 안팎이다. [perf]의 img와 same이 그 양이다. SRWZ_SAME_IMAGE=0으로 끈다.
- 정점 버퍼는 2 MiB 구간 4개를 돌려쓴다(ringVertices). 그 구간을 쓴 화면이 끝나지 않았으면 예전처럼 새 버퍼를 쓴다. SRWZ_VERTEX_RING=0으로 끈다.
- 드라이버 매핑 유지(src/drm_keep_maps.cpp): Mesa Panfrost는 버퍼를 캐시에 넣을 때마다 munmap하고 꺼낼 때 다시 mmap한다. 실행 파일이 mmap64, munmap, ioctl을 대신 받아 GEM_CLOSE 때까지 매핑을 둔다. GsThread의 커널 시간이 절반 아래로 줄었다. 5분 반 연속 실행에서 매핑 수와 메모리가 늘지 않았다. SRWZ_KEEP_MAPS=0으로 끈다. 컨테이너에서는 동작하지 않으므로 기기에서 확인해야 한다.
- 따로 만든 프레임 스킵은 없다. 많이 밀리면 fps와 게임 속도가 함께 내려간다. 짧게 밀리면 VBlank는 60을 지키고 게임이 그 화면을 제때 못 내서 fps만 내려간다. 게임 코드는 GameThread 시간의 20~23%라서 그리기를 건너뛰어도 얻는 것이 적다.
- 기기 속도는 소리를 켜고(AUDIO=1) 재야 한다. 소리를 끄면 SPU2 합성이 돌지 않아 높게 나온다. 병목은 local/vujit/devprof2.sh(기기 표본), profcat.py(일 종류별), callers.py(호출자), libprof.py(드라이버와 libc)로 찾는다. 표본의 "M K" 줄은 시스템 호출이다.
- IOP 단순 명령 묶음(IopCpuCore::runPlain): 레지스터와 RAM만 쓰는 IOP 명령은 한 루프에서 이어 실행하고, 나머지는 예전 step()으로 넘긴다. 인터럽트, 예정된 DMA와 콜백 앞에서 멈춘다. 전에는 IOP 명령 하나에 호스트 명령을 약 120개 썼다. SRWZ_IOP_PLAIN=0으로 끈다. local/vujit/iopfuzz.sh가 무작위 명령열로 두 방식을 비교한다(400회, 2,880만 명령, 차이 0).
- GIF 전송은 한 번만 복사한다(ps2_memory.cpp의 gifByRef): 전투 그림은 초당 50~75 MB가 GIF 채널로 들어온다. 전에는 GS 대기열까지 최대 네 번 복사했다. 지금은 재사용하는 버퍼에 한 번 모아 참조로 넘긴다. SRWZ_GIF_BY_REF=0으로 끈다. 두 기능을 켜고 끈 실행의 VBlank별 해시(RAM, VRAM, GS)는 3,597개 모두 같다.
- PGO 기록: 예전 기록에는 공격 연출에서 도는 함수의 실행 횟수가 0이어서 컴파일러가 안 쓰는 코드로 취급했다. SRWZ_FLAVOR=train으로 계측 빌드를 만들고 tools/srwz-train.sh로 14개 장면을 돌려 local/claude-opt/pgo/srwz.profdata를 새로 만든다. 병합에 --sparse를 써서 한 번도 돌지 않은 함수는 보통 수준으로 최적화한다. 그래서 실행 파일이 35 MB에서 63 MB로 커졌다. 기록이 바뀌면 SRWZ_PROFILE_ID가 달라져 전체를 다시 컴파일한다. 섞이면 링크에서 ProfileSummary 오류가 난다.
- 설치 전 검사는 local/vujit/check.sh 하나로 한다(공격, 정지 맵, 저장, 그 저장으로 이어하기). 초 단위 분석은 devphase.sh와 phase.py다. 42649와 42772 부근에서 나오는 "band flash" 한 건은 총구 섬광 연출이다.
- 무거운 연출 시험(local/vujit/heavy.py): BTL/SIWP.BIN은 기체 269 x 형태 3 x 무기 21개의 8바이트 항목이고 앞 두 바이트가 BTL/TWP.BIN의 연출 번호다. SIRB.BIN은 같은 순서의 스프라이트(12바이트)다. heavy.py patch 843이 만든 SRWZ_DISC_PATCH(디스크 위치:바이트)를 주면 디스크를 바꾸지 않고 시험 공격이 그 연출을 재생한다. 843, 937, 634, 440이 무거운 예다. SRWZ_FRAME_COST=파일은 VBlank마다 GsThread 비용을 적는다.
- 두 빌드의 속도 비교: 실제 시계로 돌리면 회차마다 장면이 갈려 평균 fps를 비교할 수 없다. PS2X_DETERMINISTIC=1 PS2X_GS_ASYNC=force로 같은 화면을 그리게 하고 local/vujit/devcost.sh와 same.py로 걸린 시간을 비교한다. 이 모드는 소리 장치를 열지 않으므로 실제 플레이의 fps는 아니다.
- 색 반전(shaderBlend): (Cs - Cd) * 2 + Cd처럼 정점 알파가 128을 넘는 블렌딩은 대상 계수가 0..1을 벗어나 고정 기능으로 그리면 화면이 단색이 된다. 이런 그리기는 셰이더로 섞는다.
- 스크래치패드 직접 접근: 주소가 컴파일 때 정해진 0x70000000 영역의 Load와 Store는 한 번의 메모리 접근이 된다.
- 그리기 상태 재사용(SRWZ_KEEP_STATE): 상태 번호와 팔레트가 그대로면 정점만 덧붙인다. 0은 끔, 2는 예전 방식과 대조.
- 이미지 미루기(SRWZ_LAZY_IMAGES): 페이지를 통째로 채우는 이미지가 세 번째 오면 VRAM에 쓰지 않고 내용만 기억한다(최대 48 MB). 읽는 쪽이 있으면 그때 쓴다(materialize). 0은 끔, 2는 대조.
- 팔레트 직접 읽기(SRWZ_FAST_CLUT): CSM1 팔레트를 위치표로 읽는다. 0은 끔, 2는 대조. 텍스처 캐시를 거치지 않으므로 TEXFLUSH를 빠뜨리는 게임에서는 결과가 다를 수 있다. 이 게임의 시험 장면에서는 약 150만 회 모두 같았다.
- 효과가 없어 넣지 않은 것: 팔레트를 모아서 한 번에 GPU로 올리기(GsThread 비용 1% 미만).
- 보이는 fps와 만든 fps: [perf]의 fps는 게임이 만든 장수, host와 presents는 패널에 나간 장수다. 그래픽 칩이 밀리면(gpuwait) 둘이 크게 벌어진다. 예전 빌드의 연출 843 끝부분은 48장을 만들고 26장만 보였다. 화면의 FPS 표시는 이제 보인 장수를 센다. 비교는 devcost.sh와 shown.py로 한다.
- 반투명 그리기의 짧은 셰이더(SRWZ_LITE_BLEND): 중간 반올림을 줄이고 16비트로 계산한다. Mali 컴파일러 기준 픽셀당 1.21에서 0.63 사이클이다. 그림 차이는 화소 평균 0.2(255 기준)다.
- 팔레트 그림 묶어 읽기(SRWZ_GATHER): 매 장 바뀌어 미리 펼칠 수 없는 그림은 textureGather로 색인 네 개를 한 번에 읽는다. 4.0에서 2.5 사이클이다. GLSL 3.10이 필요하다.
- 화면 표시 셰이더(SRWZ_FAST_BLIT): 두 배 줄 출력 전용이다. 픽셀마다 하던 정수 나눗셈을 없앴다. 계단 줄이기는 위아래 색 차이가 0.12를 넘을 때만 방향을 찾는다.
- 녹화(local/vujit/film.sh): 기기에서 공격 연출을 돌리며 패널로 보낼 버퍼와 스피커로 나갈 소리를 담는다. SSH로 돌린 게임은 패널 권한이 없어 fbshim.so가 버퍼 번호를 받아 kmsrec에 넘긴다. GPU는 쓰지 않지만 한 장에 CPU를 약 10 ms 쓴다. 소리는 PS2X_SOUND_DUMP다.
- 시험 공격은 집중을 먼저 건다(local/vujit/pads.py). 그냥 쏘면 명중률이 82%이고, 빗나가면 연출이 절반에서 끝나 측정값이 높게 나온다.
- 디스크는 이미지 하나로 실행한다(ps2_disc_image). ISO와 CHD를 읽고, 부트 프로그램과 IOP 모듈만 PS2X_BOOT_DIR(기본 임시 폴더)에 꺼낸다. 함수는 미리 변환한 실행 파일에 있고 그림, 소리, 맵은 필요할 때 이미지에서 읽는다. PS2X_BOOT_CRC=<hex>를 주면 부트 프로그램이 다른 판이면 시작하지 않는다(종료 코드 3).
- CHD는 chdman createdvd -c zstd -hs 16384로 만든다. Z는 3.76 GB가 2.57 GB가 된다. RG DS에서 코어 하나로 초당 83 MB(zlib은 57 MB)를 풀고 한 조각(16 KB)에 0.2 ms다. lzma, zlib, huffman, flac도 읽는다. 같은 입력으로 2,000 VBlank를 돌려 RAM·VRAM·GS 해시와 소리가 ISO와 모두 같았다. libchdr과 LZMA SDK의 소스는 PS2X_CHD_SOURCE_DIR, zstd의 해독기는 PS2X_ZSTD_SOURCE_DIR에서 가져와 실행 파일에 넣는다(BananaOS에는 libzstd가 없다). zlib은 기기의 공유 라이브러리를 처음 쓸 때 연다.
- 게임 선택(--menu <games.txt> <결과 파일> <폴더>...): 폴더의 ISO와 CHD를 부트 프로그램 이름과 CRC로 가려 보여 준다. 실행할 수 있는 이미지가 하나뿐이면 묻지 않는다. games.txt의 한 줄은 부트 이름|CRC|실행 파일|제목이다.
- 소리가 이상하던 원인 네 가지: (1) IOP의 ioman에 open, close, read, lseek이 없어서 ezbgm_driver가 DATA\VT1.BIN의 타이틀 음악을 한 번도 읽지 못하고 버퍼에 남은 내용을 반복했다. (2) sceSdRemote 세 함수를 런타임의 빈 구현에 묶어 두어 잔향 설정이 모두 버려졌다. 원래 프로젝트의 config/guest.txt대로 게임 코드를 쓰며, recompile_best.py가 이 목록을 따른다. (3) 영상 해독기가 없어 오프닝이 곧바로 끝나고 소리 버퍼의 크기도 정해지지 않았다. (4) IOP 메모리를 할당할 때 지우지 않아 찌꺼기가 소리로 나갔다. 고친 뒤 타이틀 음악은 디스크의 녹음과 상관 0.97, 오프닝 소리는 0.9999994다.
- 오프닝 영상은 자체 MPEG-2 해독기(ps2_mpeg2_video)로 재생한다. 오프닝, 중간, 엔딩 영상의 여러 구간을 기준 해독기와 비교해 화소 차이가 최대 2였다.
- 영상 재생 속도: 영상 재생기는 타이머가 일정 값이 될 때까지 도는 코드라 쉬는 때가 없다. PS2X_SLOW_CLOCK은 이것을 과부하로 보고 게임 시계를 늦췄고, 시계가 늦으면 더 오래 돌아서 40% 속도로 굳었다. 그림을 요청할 때마다 holdSlowClock(30)으로 시계를 원래 속도로 둔다.
- 영상 출력: 영상은 인터레이스 FIELD 모드(SMODE2=1)다. 예전에는 CPU가 픽셀을 하나씩 읽어 홀짝 줄을 번갈아 두 배로 늘렸다. 이제 GPU가 448줄을 모두 보여 주며, 그림은 한 장을 통째로 올린다(movieTexture). 페이지 단위로 올리면 Mali에서 한 장에 95 ms가 걸린다. RG DS에서 오프닝은 20~28장에서 30장으로, GsThread 부담은 82%에서 41%로 바뀌었다.
- 실행 중 꺼지던 문제는 그래픽 메모리 정리와 관련이 있었다(src/drm_keep_maps.cpp의 설명 참고). echo 2 > /proc/sys/vm/drop_caches로 재현하고 확인한다.
- 소리 진단: PS2X_SPU2_WAV(합성 결과), PS2X_SOUND_DUMP(스피커로 나간 값), PS2X_IOP_TRACE_IMPORTS=ioman(IOP 파일 입출력), PS2X_SPU2_REVERB=0(잔향 끔). 로그의 unhandled import는 빠진 IOP 기능이므로 먼저 본다.
- SSH로 실행하면 GPU가 powersave(200 MHz)에 머물러 느리게 나온다. 메뉴에서 켜면 performance다. 측정은 local/vujit/devsnap.sh처럼 먼저 맞추고 한다.

## 재현

저장소 상위 작업 폴더에서 실행한다. 기존 개인 변환 결과, SDK, 로컬 Docker 이미지 srwz-mesa-test:24.04가 필요하다. 게임 파일과 저장 데이터는 검사 컨테이너에서 읽기 전용이다. 실행 파일은 로컬에서만 사용한다.

```bash
SRWZ_FLAVOR=pgo bash tools/srwz-display.sh
export SRWZ_BIN="$PWD/SRWZ-native/local/rgds-display-pgo/srwz-display"
SRWZ_GS_BUILD="$PWD/SRWZ-native/local/rgds-display-pgo/build" bash tools/srwz-gs-parity.sh
bash tools/srwz-display-verify.sh
bash tools/srwz-display-story.sh female
bash tools/srwz-display-story.sh male
RUNS=3 bash tools/srwz-display-bench.sh "$PWD/SRWZ-native/local/claude-opt/repro.BMw8bi/s15000.bin" 15060 \
  "$PWD/SRWZ-native/local/rgds-tuned/srwz-repaired-expanded" \
  "$PWD/SRWZ-native/local/claude-opt/srwz-opt13" "$SRWZ_BIN"
```

PGO는 tools/srwz-train.sh가 만든 로컬 실행 프로파일을 사용한다. 소스가 달라진 함수의 계수는 컴파일러가 무시한다. SRWZ_FLAVOR=fast는 프로파일 없이 별도 디렉터리에 빌드한다. 두 설정 모두 스테이지의 소스, 빌드 디렉터리 및 출력이 일치하도록 구성했다. 기존 스테이지와 패치가 다르면 SRWZ_STAGE에 새 경로를 지정할 수 있다.

## 검증과 해석

- 검증용 실행은 인터프리터와 AOT 경로를 각각 실행한다. 시점별 RAM, VRAM, GS 표시 레지스터, 사이클, 캡처 RGBA를 비교한다. 추가로 VU가 반환할 때마다 상태 및 데이터의 해시를 기록하고 PATH1 패킷의 길이와 해시를 전송 순서대로 비교한다.
- 성능 측정은 해시 기록과 캡처를 끄고 같은 입력의 60틱을 실행한다. 실행 순서를 바꾸며 세 번 측정한다. 프로세스 시작과 마지막 스냅샷 저장을 포함하고 컨테이너 시작은 제외한다. Docker의 ARM64 CPU 합성 기준이며 RG DS의 실제 FPS는 별도 측정 대상이다.
- 기기에서는 roms/ports/srwz-kr/logs/display.log에 첫 줄의 실행 파일 식별자와 계측값을 남긴다. tools/srwz-display-log.py로 확인할 수 있다. compiled는 재사용이 포함된 누적 처리량이다. packed와 reused는 그중 묶어 계산한 양과 다시 사용한 양이다. fallback과 budgets는 일반 실행 경로로 전환한 양과 호출당 실행 한도에 도달한 횟수다.
- 실기기에서만 발생하는 문제는 로그의 정확한 시점과 해당 장면으로 구분한다. 메뉴가 멈추면 missing-target부터, 3D에서 느리면 VU1 상위 진입점과 reused 비율부터 확인한다. 예외가 없어도 화면 진행은 캡처로 따로 확인한다.

2026-12-22 작업에서 사용자가 3D 화면 흔들림과 느린 장면 전환을 다시 보고했다. 기존 6개 체크포인트 비교와 합성 검사는 실제 기기의 이 증상을 재현한 검사가 아니다. 기기 없이 흔들림 수정 완료로 판단하지 않는다.

GPU의 SRWZ_DISPLAY_TRACE=1은 그리기 대상, 원래 XYOFFSET, scissor, 첫 정점의 좌표를 최대 128건만 기록한다. 원래 반 픽셀 보정을 바꾸지 않는다. 진단은 기본으로 꺼져 있다. 정점 루프 내부의 상하 명령 호출을 인라인으로 합치는 후보는 별도로 출력 일치와 처리 시간을 비교한다. 기존 설치 패키지는 후보 검사만으로 자동 교체하지 않는다.
