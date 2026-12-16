# 모터페스트 · ARM64 Venus 재현과 수정

2026-12-15 KST · [앞선 t23 실행](2026-12-15-motorfest-fex-results.md)에서 Thunk의 ARM64 Vulkan 로더까지 확인했으나 Venus는 관측되지 않았다. t23 정상 종료본에서 t24를 복제하고 같은 개발 런처와 MoltenVK, 8 vCPU, 24GiB, 1280×800을 유지했다.

## 게임과 분리한 검사

[동일한 X11 검사 소스](../../../work/fex/venus.c)를 로컬 Debian ARM64의 clang-19와 Steam Runtime 4 x86-64 SDK의 gcc로 각각 빌드했다. 빌드 명령의 공통 부분은 다음과 같다. ARM64는 기존 Vulkan-Headers의 include 디렉터리를 추가했다.

```sh
clang-19 -I"$VK_INCLUDE" -Wall -Wextra -Werror venus.c -lX11 -l:libvulkan.so.1 -o arm
gcc -Wall -Wextra -Werror venus.c -lX11 -lvulkan -o x64
```

SteamOS 데스크톱의 전용 폴더에 두 실행 파일과 [venus.sh](../../../work/fex/venus.sh), [venus-host.sh](../../../work/fex/venus-host.sh)를 함께 두고 해시를 검사했다. arm은 SteamOS 네이티브에서 직접 실행한다. 나머지는 합성 Steam App ID 0, 별도 compatdata, FEX와 SLR 4를 사용한다. 기존 게임과 같은 X11 이미지 수 옵션, FEX_SMCCHECKS=full을 적용했다. 게스트에서 `bash venus.sh arm`, `bash venus.sh x64`, `bash venus.sh thunk`, `bash venus.sh fixed` 순으로 실행했다. FEX 재실행 사이에 15초를 뒀다.

| 경로 | 관찰 결과 |
|---|---|
| ARM64 직접 | Venus 선택, 3회 표시 성공 |
| FEX x86-64 기본 | Venus 선택, 3회 표시 성공 |
| FEX Vulkan Thunk 기존 | vkCreateInstance에서 -9, 로더에 Found no drivers |
| FEX Vulkan Thunk 수정 | 연속 2회 실행, 각각 Venus 선택과 3회 표시 성공 |

성공 판정은 드라이버 ID 22, Xlib 표면과 스왑체인 생성, 빨강·초록·파랑 순서의 지우기 명령 제출, vkQueuePresentKHR와 큐 완료 3회, 정상 종료다. 실제 픽셀은 대조하지 않았다. 최초 검사에서 ARM64와 수정 Thunk가 첫 표시 뒤 VK_SUBOPTIMAL_KHR(1000001003)를 반환했다. 이미지 획득과 표시가 가능한 상태이므로 해당 반환을 별도 기록하고 계속하도록 검사기를 수정한 후 위 표 전체를 재실행했다. 창 크기 변경을 처리하는 장시간 렌더링 검사는 아니다.

## 실패 원인과 수정 범위

SLR 4의 기본 드라이버 목록은 x86·x86-64용이었다. FEX 호스트의 ARM64 로더는 /run/gfx/main/usr/lib/libvulkan_virtio.so(ELF 62)를 열 수 없었다. 게스트의 /usr/share/vulkan/icd.d/virtio_icd.aarch64.json을 그대로 지정해도 컨테이너 안에서 그 JSON을 열지 못했다. 합성 FEX 프로세스의 파일시스템에서 /run/host/usr/lib/libvulkan_virtio.so(ELF 183)를 따로 확인했다.

venus-host.sh는 설치된 ARM64 매니페스트 사본의 라이브러리 경로를 위 경로로 바꾸고 FEX_HOSTENV를 통해 호스트 로더에만 VK_DRIVER_FILES를 전달한다. 실행 종료 시 임시 매니페스트를 지운다. 시스템 ICD, 게임 파일, Proton과 FEX 배포본은 수정하지 않는다. 이 방법은 해당 FX·SteamOS 경로에 한정된다.

## 실게임 시험

Steam 2698940의 격리된 x86-64 Experimental과 기존 캐시를 사용했다. 진단을 위해 설정한 실행 옵션과 스크립트는 시험 사본에만 적용했다.

- T1은 기존 Thunk 조건에 드라이버 수정만 적용했다. FX 실행 677초, play 0초였다. 게임 파일명이 포함된 프로세스만 선별한 결과에는 Vulkan 라이브러리 행이 없었다. Steam 대기 화면에서 종료했다.
- T2는 수정 Thunk에 FEX_MAXINST=1024를 추가하고 FEX 프로세스 전체 중 Vulkan 매핑이 있는 대상을 구분했다. FX 실행 688초, play 0초였다. ARM64 libvulkan_virtio.so를 262개 표본에서 확인했다. 132개는 explorer, 130개는 이름을 분류하지 못했다. 게임 본체가 해당 드라이버로 그렸다는 증거는 없다. 제한된 오류 키워드 수집에서 wrong ELF와 VK_EXT_swapchain_maintenance 관련 문자열이 있었으나 호출의 반환값이나 실패 주체를 특정할 수 없다. 이 문자열을 게임 실패 원인으로 단정하지 않는다.
- T3는 SLR 4의 합성 시험이 생성한 Config.json을 별도 설정 디렉터리에 복사하고 FEX_APP_CONFIG_LOCATION을 그 디렉터리로 지정했다. AppConfig/x64.json의 HostEnv와 ThunksDB.Vulkan으로 합성 프로그램에서만 ARM64 경로와 세 번의 표시 성공을 확인했다. 같은 내용을 Steam_2698940_TheCrewMotorfest.exe.json에 적용했다. 682초간 타이틀이 나오지 않았고, 수집한 Venus 매핑 275건은 모두 x86-64였다. 게임 본체에서 설정이 읽혔는지 또는 드라이버를 열기 전에 종료됐는지는 미확인이다. 게임용 설정으로 채택하지 않았다.
- 대조 실행은 별도 래퍼 없이 아래 옵션을 사용했다. 14:28:25 Return을 1914ms 누른 뒤 14:28:44에 로딩 로고를 확인했다. 첫 60초 표시 추정 33회, 300초 279회(약 0.93회/초), 교체 0회, 구간별 flush 간격 중앙값 약 1168ms였다. 5분 후에도 로딩 화면이었다. 이번 시험에서 사용자 입력 중에는 관찰과 자동 입력을 중단했으므로 화면 관측은 연속적이지 않다.

```text
vk_x11_override_min_image_count=3 vk_x11_strict_image_count=true FEX_SMCCHECKS=full FEX_MAXINST=1024 %command%
```

**결론** — 독립 Vulkan 검사에서 ARM64 드라이버 탐색 오류는 해결했다. 수정한 경로를 포함한 실게임 세 번은 타이틀 이전에서 진행되지 않았다. 기본 x86-64로는 타이틀을 통과했다. 실제 로그인·월드 진입·주행·저장 성공은 확인하지 못했다.

## 다음 개발 순서

1. 독립 검사를 Proton의 일반 Windows Vulkan 예제로 확장한다. 동일한 SLR 4에서 Wine의 장치 확장 열거, vkCreateDevice 결과, 첫 스왑체인 생성과 표시를 기본·수정 경로로 비교한다. 이번 독립 검사는 Linux Xlib 경로만 통과했다. 지원 여부를 확인하지 않은 확장 이름을 임의로 숨기거나 추가하지 않는다.
2. 실행 파일별로 FEX가 선택한 앱 설정 이름과 최초·최종 Vulkan 호출의 결과만 기록한다. 4초마다 수집한 라이브러리 매핑은 짧은 초기화 실패를 놓칠 수 있다. 게임을 다시 돌리기 전 합성 Windows 예제에서 Wine 실행 파일별 설정과 ARM64 매핑이 함께 확인돼야 한다.
3. 기존 x86-64 경로의 타이틀 이후 지연은 별도 문제다. FEX 통계와 게스트 present 대기를 동일한 시간축에서 비교하고, 로그인·월드 진입은 실제 화면 단계로 판정한다.

시험 사본의 ~/mf25에 수정된 독립 검사와 요약, ~/mf43에 T1~T3 계측을 보존했다. 호스트 ~/.local/share/fx-u1111/t24의 b0는 초기 재현, b1은 수정 후 검증이다. b1/vm.stderr에서 T1 2206~3143행, T2 5777~7379행, T3 10365~11325행, 대조 실행 로딩 11924~12190행을 참조한다. 원본 로그와 계정 정보는 공유하지 않는다.

Steam 속성에서 실행 옵션 공란과 기본 Experimental ARM64를 다시 확인했다. 읽기 전용 반입 디스크를 분리했고 게스트 FEX 해시 앞 12자리는 ee5822ea796f였다. 시험 VM의 System Power Off와 종료 코드 0, 남은 VM과 t24의 PNG 각 0개, 빌드 컨테이너 종료를 확인했다. 시작 전후의 호스트 설정 plist와 원본 및 t23 디스크의 inode·수정 시각·크기가 일치했다. t24는 보존했고 호스트 여유 공간은 종료 시 약 39GiB였다.
