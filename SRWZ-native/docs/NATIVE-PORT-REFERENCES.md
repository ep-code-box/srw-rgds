# 슈로대 Z · 네이티브 포팅 참고 사례

2026-12-19 조사. 아래 구동 상태는 프로젝트가 공개한 문서·상태표를 기준으로 한다. 이번 작업에서는 해당 게임들을 직접 실행하거나 RG DS에서 성능을 측정하지 않았다. 읽은 저장소 문서는 local/port-references에 커밋별로 보관했고 manifest.json에 출처를 기록했다.

## 우선 참고할 여섯 프로젝트

| 사례 | 공개된 상태와 구조 | 슈로대에 참고할 것 | 적용 제약 |
|---|---|---|---|
| [OpenGOAL · Jak 1/2/3](https://opengoal.dev/docs/faq/) | FAQ는 세 게임 모두 끝까지 진행 가능하다고 설명한다. GOAL 복원과 전용 컴파일러가 기반이다. | 복원한 코드와 플랫폼 구현의 경계를 명확히 유지하는 방식. | x86-64/AVX 기반이다. GOAL 전용 도구를 슈로대에 적용할 수 없다. |
| [NFSHP2-R36S](https://github.com/manuelpllull/NFSHP2-R36S/blob/master/docs/R36S_PORT.md) | R36S 실기기 기록이 있고 C로 재구현한 게임과 citro3d/citro2d GLES 호환층을 쓴다. | Mali에서 draw call·업로드·swap 비용을 따로 측정하고 캐시·배치를 적용하는 방법. | armhf가 기본이다. 문서는 aarch64 디스크 레코드 로딩 미완료를 명시한다. R36S 결과를 RG DS 결과로 볼 수 없다. |
| [ICO PC](https://github.com/nathanialf/ico-pc/blob/main/docs/port/ARCHITECTURE.md) | 게임 C 코드와 호스트 플랫폼층, GS/VU1 대체 렌더러가 분리된다. VU 프로그램 계열별 셰이더와 렌더 명령 재생 구조를 문서화한다. | VU 입력·출력 의미를 복원하고 셰이더로 옮기는 구조, 저장 프레임 재생 검사. | ARM64 패키지 제공과 ARM Linux GLES 실기기 검증은 다르다. README는 해당 GLES 경로가 기기에서 미검증이라고 명시한다. |
| [Burnout 3 native](https://github.com/u0rhs/burnout3-native/blob/main/docs/TECHNICAL.md) | 게임 코드를 AOT로 빌드하고 32비트 게임 주소를 유지한다. 장면 상태에서 그리는 렌더러와 strict 실행·시나리오 비교를 설명한다. | 미구현 함수를 실패로 처리하는 기준, 기능별 시나리오 검사, 게임의 그리기 함수 수준에서 GPU로 넘기는 구조. | 기록 비교는 자체 부동소수점 모델 안의 비교이며 원본 PS2 실측과 동일하지 않다고 구분한다. SDL3 GPU 백엔드와 게임별 복원 코드는 슈로대/GLES에 그대로 옮길 수 없다. |
| [SafeHouse · Sly](https://github.com/FridiNaTor1/SafeHouse) | 상태표는 Sly 1 플레이 가능, Sly 2 끝까지 플레이 가능, Sly 3 개발 중으로 구분한다. Linux ARM 패키지도 안내한다. | 게임·지역별 지원표와 배포·진행 상태를 구분하는 운영 방식. | 공개 상태표를 확인한 수준이다. 이번 조사에서 런타임 전체 소스와 RG DS 실행은 검증하지 않았다. |
| [Zelda64Recomp](https://github.com/Zelda64Recomp/Zelda64Recomp) | N64Recomp로 게임 코드를 변환하고 RT64로 그래픽을 처리한다. 렌더링 프레임률과 게임 진행 속도를 분리한다. | CPU 변환, 그래픽, 호스트 기능을 나누는 구조와 게임 속도 보존. | N64용이며 RT64의 그래픽 요구사항이 있다. PS2 GS/VU/GLES 구현을 대체하는 코드로 사용할 수 없다. |

OpenThievius는 조사 당시 README가 디컴파일 완료와 포트 미착수를 구분하므로 구동 성공 사례로 세지 않았다. ProjectCane은 검색 결과와 열린 페이지의 시점·설명이 달라 별도 성공 개수에 넣지 않았다. Sly 관련 현재 상태는 SafeHouse 원문 상태표를 인용했다.

## 현재 슈로대 작업에 반영할 판단

1. 검증용 그래픽 명령을 저장하고 독립적으로 재생하는 도구가 우선이다. ICO의 [렌더러](https://github.com/nathanialf/ico-pc/blob/main/docs/port/RENDER.md)와 [검사 체계](https://github.com/nathanialf/ico-pc/blob/main/docs/port/TESTING.md)가 구체적인 참고 자료다. 현재 gs_parity는 합성 명령만 검사한다. 게임의 실제 프레임을 기록하는 단계는 아직 구현하지 않았다.
2. 슈로대가 자주 사용하는 VU 프로그램의 입력 배열, 행렬, 클리핑, GIF 출력을 먼저 식별한다. 그 의미가 확인된 경로부터 셰이더나 C++ 함수로 옮기는 것이 장기적인 후보이다. 현재 명령별 AOT와 비교할 실험이 필요하며 속도 향상을 미리 확정할 수 없다.
3. NFS의 [실기기 성능 기록](https://github.com/manuelpllull/NFSHP2-R36S/blob/master/docs/R36S_OPTIMISATION_BACKLOG.md)처럼 게임 처리, 명령 생성, 드라이버 호출, GPU 작업, swap 대기를 구분한다. Docker FPS를 RG DS 성능의 대용으로 사용하지 않는다.
4. 부팅·주인공 선택·선택 확정·첫 맵·전투·인터미션·저장/불러오기를 별도 시나리오로 검사한다. 남주인공과 여주인공 경로도 각각 검사한다. 이전 0x757740 실패는 그래픽 검사와 별개인 게임 코드 진입점 누락이었다.
5. 기준 화면은 원본 PS2 또는 신뢰할 수 있는 에뮬레이터의 동일 장면으로 확보해야 한다. 자체 CPU/GPU 결과가 같다는 사실만으로 원본과 같은 화면이라고 판단하지 않는다.
6. 배포할 실행 파일에는 선택한 overlay 진입점과 VU 프로필이 들어 있는지 빌드 시 검사하고, 실제 그 파일을 대상으로 시나리오를 돌린다. 이전 Display의 별도 작업 수정 누락을 반복하지 않기 위한 조치다.

## 지금 가져올 수 있는 것과 새로 필요한 것

바로 도입할 수 있는 것은 검사 시나리오, 기록·재생 설계, 기기 계측 항목, 지원 상태표와 빌드 검증이다. NFS의 일부 캐시 설계도 참고 가능하지만 슈로대에는 이미 비동기 GS와 부분 텍스처 업로드가 있다.

게임 전용 네이티브 렌더러는 큰 별도 개발이다. 슈로대의 장면·텍스처·VU 데이터 의미를 복원해야 하며, 다른 게임의 렌더러 파일을 교체하는 것으로 완성되지 않는다. 이번 조사는 문서와 구조 비교를 정리한 작업이며 실행 파일을 바꾸거나 기기에 추가 배포하지 않았다.
