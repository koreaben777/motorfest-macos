# Wine `NtRaiseHardError` 서비스 알림 표시 패치

대상: [ValveSoftware/wine](https://github.com/ValveSoftware/wine) `9e1b158b072aa45e46e316b60cfac44dedeaed3b`(Proton `experimental_11.0`가 고정한 커밋, D13 참조). 일반 Wine 호환성 수정이며 게임별 예외는 없다.

## 무엇을 바꾸나

수정 전 `NtRaiseHardError`는 모든 호출에 FIXME 한 줄을 남기고 `STATUS_NOT_IMPLEMENTED`를 돌려준다. 그래서 서비스 알림의 본문과 제목은 사용자에게 보이지 않고 로그에도 남지 않는다.

패치 후에는 x86-64 64비트 프로세스의 `STATUS_SERVICE_NOTIFICATION`(`0x40000018`, `0x10000000`이 붙은 `0x50000018` 포함)을 처리한다. 인자 2~4개, 마스크 `0x3`, 순서는 본문, 제목, MB 스타일, timeout이다. 조건을 만족하면 실제 메시지 상자를 띄우고, 누른 버튼을 `HARDERROR_RESPONSE`로 돌려준다.

| 파일 | 변경 |
|---|---|
| `dlls/ntdll/unix/system.c` | 인자 검증과 안전한 복사, 표시 조건 확인, user32 콜백 호출, 응답 변환, 전용 진단 채널 |
| `include/ntuser.h` | `ALL_USER32_CALLBACKS` 끝에 `ServiceNotification` 하나와 포인터 없는 패킷 구조체 추가 |
| `dlls/user32/user_main.c` | `User32ServiceNotification`: 패킷을 검사하고 `MessageBoxW` 호출 |
| `dlls/wow64win/user.c` | 같은 표에 넣을 항목이며, 호출되면 `STATUS_NOT_SUPPORTED`를 돌려준다 |
| `include/winternl.h` | `ResponseTryAgain`, `ResponseContinue` 추가(Windows 값 9, 10) |

## 설계와 근거

- **경로** · Wine의 Unix 쪽 ntdll은 창을 만들 수 없다. Wine은 Unix 쪽에서 PE 쪽 user32를 부를 때 `KeUserModeCallback`과 `PEB->KernelCallbackTable`을 쓰며, win32u도 같은 방식을 쓴다. 이번 패치도 이 경로에 콜백 하나를 더했다. 콜백 표는 user32, wow64win, win32u(이름 표)가 같은 매크로로 만들기 때문에 끝에 추가해도 기존 번호는 바뀌지 않는다.
- **표시 조건** · 아래 조건을 모두 만족할 때만 표시한다.
  - user32가 콜백 표를 설정했고, 새 슬롯이 비어 있지 않다. 슬롯이 빈 이전 user32와 섞여 있으면 표시하지 않는다.
  - wow64 프로세스가 아니다.
  - timeout이 없거나 `INFINITE`다.
  - `0x10000000`이 없으면 프로세스의 `SEM_FAILCRITICALERRORS`(0x1)와 스레드의 `RTL_SEM_FAILCRITICALERRORS`(0x10)가 모두 꺼져 있다.
  - Response 포인터에 쓸 수 있다.
  - 다른 상자를 표시하고 있지 않다. 프로세스 단위로 한 번에 하나만 표시하며, 같은 상자의 메시지 루프에서 다시 들어온 요청도 표시하지 않는다.
  - user32 쪽에서 창 스테이션이 `WSF_VISIBLE`이다.
  - `MessageBoxW` 결과가 양수인 버튼 ID다.
- **거부(기존 동작 유지)** · 다음 입력은 해석하기 전에 거부한다.
  - 대상이 아닌 상태값
  - `OptionShutdownSystem`(6) 이상이거나 범위 밖인 응답 옵션. 버튼은 스타일이 정하므로 0~5는 받는다.
  - 인자 수가 1개 이하이거나 5개 이상인 경우, 마스크가 `0x3`이 아닌 경우
  - `MB_TYPEMASK`가 6보다 큰 경우
  - 잘못된 포인터, 홀수 Length, `Length > MaximumLength`, 중간에 NUL이 있는 문자열
  - 본문 2048, 제목 256 UTF-16 코드 단위 초과. 콜백 패킷은 사용자 스택에 복사되므로 길이를 제한한다. 긴 문자열은 잘라서 보여 주지 않고 거부한다.
- **응답** · 상자를 실제로 표시하고 응답을 저장했을 때만 `STATUS_SUCCESS`를 돌려준다. IDOK→6, IDCANCEL→3, IDABORT→2, IDRETRY→7, IDIGNORE→4, IDYES→8, IDNO→5, IDTRYAGAIN→9, IDCONTINUE→10으로 바꾼다. 그 밖의 경우(0, -1, 알 수 없는 ID, 콜백 실패, 응답 쓰기 실패 포함)에는 성공이나 사용자 답을 꾸며내지 않는다. 수정 전과 같은 FIXME 한 줄과 `STATUS_NOT_IMPLEMENTED`를 돌려주고 Response는 건드리지 않는다.
- **메모리** · 사용자 메모리 읽기에는 `virtual_uninterrupted_read_memory`를 쓴다. 응답 쓰기는 `virtual_check_buffer_for_write`로 먼저 확인하고, 상자가 닫힌 뒤 `virtual_uninterrupted_write_memory`로 다시 검사하며 쓴다. 표시하는 동안 대상 메모리가 바뀌는 경우에 대비한 것이다.
- **재진입** · `MessageBox`로 넘길 때 `MB_SERVICE_NOTIFICATION`(0x00200000)과 `MB_DEFAULT_DESKTOP_ONLY`를 지운다. Wine `winuser.h`의 `MB_SERVICE_NOTIFICATION`은 NT 3.x 값 0x00040000이라 `MB_TOPMOST`와 같으므로 숫자로 지정했다(합성 테스트에서 발견).
- **표시 한계** · 고정 Wine의 `MessageBoxTimeoutW`는 timeout을 지원하지 않는다. 유한 timeout을 무시하고 무기한 기다리게 하지 않도록, 유한 timeout이 있는 알림은 표시하지 않는다. 디스플레이 드라이버가 없으면 `MessageBoxW`가 0을 돌려주므로 표시하지 않은 것으로 처리한다. 상자가 떠 있는 동안 그 스레드가 끝나면 표시 중 표시가 남아, 그 프로세스의 이후 알림은 표시되지 않는다(안전한 쪽의 실패).

## 진단 로그

- 본문과 제목은 기본으로 꺼진 전용 채널에서만 출력한다. `WINEDEBUG=+harderror`를 지정해야 한다. 이 채널이 꺼져 있으면 새 문자열을 출력하지 않는다. 기존 FIXME 줄에도 문자열 내용은 없다. Proton 로그 설정에서의 동작은 확인하지 않았다.
- `debugstr_wn`은 300바이트 버퍼를 쓰고, 한글 한 UTF-16 코드 단위를 5바이트(`\d569`)로 출력한다. 그래서 약 57 코드 단위 뒤는 잘린다. 이 패치는 본문과 제목을 32 코드 단위 조각(`text[0]`, `text[32]` …)으로 나눠 지원 길이 안의 끝부분까지 출력한다.
- 출력 시점은 본문·제목 복사와 NUL 검사를 마친 직후다. 그 앞 단계(상태값, 옵션, 인자 수, 마스크, 스타일, 포인터, Length, 길이 한도, 중간 NUL)에서 거부한 입력은 출력하지 않는다. 그 뒤 단계(유한 timeout, 오류 모드, user32 미초기화, wow64, Response 포인터, 표시 중, 보이지 않는 창 스테이션, MessageBox 실패)에서 표시하지 않는 알림은 채널이 켜져 있으면 출력된다.
- 다른 기존 추적도 표시 문자열을 남길 수 있다. `+all`은 이 채널을 포함하고, `+relay`나 `+msgbox` 같은 user32·대화상자 관련 채널도 해당될 수 있다. 민감한 실행에서는 채널을 좁게 지정한다.

## 재현

```sh
./check.sh /tmp/wine-nthe-a            # 패치 적용 검사와 합성 테스트(git, python3, clang)
./check.sh /tmp/wine-nthe-b --compile  # 위 검사 + 패치한 번역 단위와 PE DLL 실제 빌드
```

각 경로는 아직 없는 새 경로여야 한다(있으면 `mkdir`에서 멈춘다). 다른 인자는 실행 전에 거부한다. `--compile`에는 PATH의 bison 3 이상, autoconf 2.71 이상(GNU m4 1.4.8 이상), llvm-mingw의 `x86_64-w64-mingw32-gcc`가 필요하다. 전역 설치 없이 각 공식 배포본을 별도 디렉터리에 풀어 PATH에 넣으면 된다. Valve 트리에 없는 생성 파일(`configure`, `server_protocol.h`, `ntsyscalls.h`, `wine/vulkan.h`)은 Proton 빌드처럼 트리 안의 생성기로 만든다.

합성 테스트는 고정 원본에서 함수 본문을 **그대로 잘라** 실제 Wine 헤더와 함께 컴파일한다(`test/extract.py`). 검사용 대역은 Unix 쪽 도우미(`virtual_*`, `KeUserModeCallback`, `NtQueryInformationProcess`, TEB/PEB, wow64 여부), 디버그 출력(채널 on/off와 로그 버퍼), user32 쪽 `MessageBoxW`, 창 스테이션 조회(`NtUserGetProcessWindowStation`, `NtUserGetObjectInformation`), `NtCallbackReturn`이다. 실제 Wine의 콜백 경계 자체는 대역이다. 실제 창이나 알림은 띄우지 않는다. 문자열은 합성 한국어와 `SYNTH-…` 식별자만 쓴다.

## 별도 Wine에서의 수동 확인

```sh
x86_64-w64-mingw32-clang -O2 -Wall -o notify.exe test/notify.c
WINEPREFIX=/새/빈/prefix WINEDEBUG=+harderror wine notify.exe
```

패치한 Wine에서는 합성 제목과 본문이 있는 확인 상자가 뜨고, 확인을 누르면 `status 0 response 6`(종료 코드 0)이 나온다(아래 Linux 검증에서 확인). 수정 전 Wine에서는 상자 없이 `status 0xc0000002 response 85`(종료 코드 1)가 나와야 한다(수정 전 Wine 실행은 하지 않았다). `notify.exe`는 Wine이 아니면 아무것도 하지 않는다. 기존 prefix나 게임 환경에서는 실행하지 않는다.

## 이 맥에서의 검증 결과(2026-12-14)

- 공식 원본은 `git fetch --depth 1`로 받았고, 커밋 해시 일치를 확인했다. `git apply --check`는 통과했다.
- 합성 테스트 결과는 다음과 같다.
  - 수정 전: 6개 검사 통과. stub 반환, 응답 불변, 콜백 0회, trace를 켜도 문자열 없음.
  - 수정 후 ntdll: 298개 검사 통과.
  - user32 처리기: 19개 검사 통과.
  - 대상이 아닌 호출의 기본 로그 줄은 수정 전과 같다.
- scratch에서만 한 변이 실험이 있다. 옵션·스타일 검사 제거, 임의 응답 허용, 재진입 방지 제거, 기본 로그 노출, 긴 문자열 자르기, 유한 timeout 대기, 이전 user32 슬롯 무시, 오류 모드 무시, 검사 없는 응답 쓰기의 10가지 변이를 만들었고, 하네스가 모두 실패로 잡았다.
- 실제 빌드(macOS x86-64 호스트, Rosetta, llvm-mingw 20261117)는 두 번 했다.
  - 별도 전체 빌드(`make -k`, 수정 전/후): 패치로 인한 새 경고나 오류가 없었고, 실패한 파일 목록은 수정 전과 같았다. system.c의 기존 경고 3건은 줄 번호만 이동했다. 이 빌드에서 `ntdll.dll` 링크도 확인했다.
  - `check.sh --compile`(새 경로에서 처음부터): Unix `dlls/ntdll/unix/system.c`, `dlls/win32u/syscall.c`, PE `dlls/user32/user_main.c`, `dlls/wow64win/user.c`, PE 링크 `user32.dll`, `wow64win.dll`, 그리고 `notify.exe`가 통과했다.
- `test/notify.c`는 크로스 컴파일만 확인했고 실행하지 않았다.

## Linux x86-64 빌드와 실제 실행 검증(2026-12-14, 맥 기록 이후)

위 맥 기록과는 별도로 한 두 번째 검증이다. 패치 파일은 바꾸지 않았다.

- **빌드** · Docker Desktop의 `linux/amd64` Debian trixie 13.8 컨테이너에서 했다. 이 컨테이너는 Rosetta 번역으로 실행되며, VM 커널은 aarch64 linuxkit이다. 고정 커밋 원본에 패치를 적용해 64비트 전용(`--enable-win64`)으로 전체 빌드했고, 원본의 트리 해시 `507854da…`가 일치했다.
  - 컴파일러는 gcc 14와 `x86_64-w64-mingw32-gcc` 14-win32다. X11, freetype, fontconfig, EGL/GL, libdrm을 포함했다. 최종 `make`는 rc=0이었다.
  - 패치 대상은 5개 파일이다(C 파일 3개, 헤더 2개). 빌드 로그에서 C 파일 3개와 `win32u/syscall.c`를 확인했다. 새 경고나 오류는 없었고, `system.c:909`의 기존 경고 1건만 나왔다.
  - 첫 빌드는 EGL 개발 파일이 없어 `win32u/opengl.c`에서 실패했다. 고정 원본의 조건부 정의 문제이며 패치와는 무관하다. `libegl-dev libgl-dev libdrm-dev`를 설치하고 같은 옵션으로 다시 configure해 해결했다.
- **설치 보완(필수)** · Valve 트리의 `preloader_exec`(`dlls/ntdll/unix/loader.c`)는 64비트 자식 프로세스를 Proton 배치인 `lib/wine/i386-unix/wine64(-preloader)`로 실행한다. 64비트 전용 `make install`에는 이 디렉터리가 없다. 그래서 wineboot가 exit 1로 실패하고 `kernel32.dll` c0000135가 난다.
  - 설치 후 `cp -p lib/wine/x86_64-unix/{wine64,wine64-preloader} lib/wine/i386-unix/`로 맞췄다. 소스는 고치지 않았다.
  - 설치본의 `ntdll.so`, `user32.dll`, `wineserver`, `x86_64-unix/wine`은 빌드 산출물과 sha256이 같다.
- **실행 환경** · QEMU 10.0.13 `qemu-system-x86_64 -accel tcg -cpu max -smp 6 -m 4096 -nic none`으로 Debian `6.12.121+deb13-amd64` 커널을 부팅한 임시 게스트다. QEMU는 arm64 컨테이너 안에서 실행했고 KVM은 쓰지 않았다.
  - rootfs는 빌드 컨테이너를 `docker export`한 뒤 `mkfs.ext4 -d`로 새로 만든 이미지 파일이다.
  - 게스트 안에서 `test/xvfb-check.sh`가 다음을 순서대로 한다.
    1. 새 Xvfb `:77`과 새 빈 WINEPREFIX를 만든다.
    2. 실행한 `notify.exe`의 창을 찾는다. `test/locate.c`는 확인 버튼 좌표를 읽기만 한다.
    3. 창을 PNG로 캡처하고 X 포인터로 실제 버튼을 클릭한다.
- **결과(PASS)** · QEMU 게스트는 매번 새 디스크로 세 번 실행했다.
  - 1차는 검사 스크립트의 버그(프로세스 맵 기록 단계)로 클릭 전에 멈췄다. 이 버그를 고친 2차와, 디스플레이 사용 중 검사를 추가한 최종 스크립트로 한 3차가 모두 PASS였다.
  - 게스트의 `uname -m`은 x86_64이고 CPU는 `QEMU TCG CPU`이며 `/run/rosetta`는 없다.
  - 실행 중인 notify 프로세스의 exe는 `/opt/wine-nthe/lib/wine/x86_64-unix/wine-preloader`다. 이 프로세스는 새 설치본의 `ntdll.so`, `win32u.so`, `winex11.so`, `user32.dll`을 매핑했다.
  - 출력은 `status 0 response 6`이고 종료 코드는 0이다. 클릭 후 창은 사라졌고 X 서버는 정상이었다.
  - 패치에만 있는 `+harderror` 채널이 본문과 제목을 출력했다.
  - 화면은 [`evidence/linux-x86_64-notify-box.png`](evidence/linux-x86_64-notify-box.png), 요약 로그는 [`evidence/linux-x86_64-result.txt`](evidence/linux-x86_64-result.txt)에 있다.
  - 같은 설치본을 Rosetta 컨테이너에서 실행해도 PASS였고 창 PNG는 바이트 단위로 같았다. 다만 prefix 생성 중 Rosetta 어설션(`xsave_header.xfeatures`, rt_sigreturn)이 한 번 보였으므로 판정 근거는 QEMU 결과로 삼는다.
- **최종 wineboot.log의 경고** · `wine: failed to start L"C:\\windows\\syswow64\\rundll32.exe": c0000135`가 남는다. 64비트 전용 빌드라 32비트(syswow64) 구성요소가 없어서 나는 것이다. 64비트 prefix 생성과 notify 성공과는 별개다.
- **한글 표시** · `fonts-nanum`을 설치했다. 그리고 시험 prefix에서만 `FontSubstitutes`의 `Tahoma`를 `NanumGothic`으로 지정했다. 이 지정이 없으면 한글이 네모로 나온다. `FontLink\SystemLink`는 Valve win32u가 코드페이지를 갱신할 때 기본값으로 덮어써서 효과가 없었다.
- **시험 prefix에만 둔 설정** · 창 관리자가 없으므로 `X11 Driver\Decorated=N`을 넣어 Wine이 제목 표시줄을 직접 그리게 했다. 또 prefix를 만들 때(wineboot)만 `WINEDLLOVERRIDES="mscoree,mshtml="`로 Mono/Gecko 설치 창을 건너뛰었다.

### Linux 재현 절차

재사용 묶음은 이 맥의 `~/.local/share/wine-nthe/valve-9e1b158b-nthe-20261214/`에 있다. 묶음에 든 파일은 다음과 같다.

- 설치본 `wine-nthe-linux-x86_64.tar.gz`(`/opt/wine-nthe`, i386-unix 보완 포함)
- `notify.exe`, `locate.exe`, `run.sh`
- 패치와 소스, `BUILD-INFO.txt`(configure 명령과 파일별 해시), 증거, `SHA256SUMS`

묶음의 `run.sh`는 작업공간의 `test/xvfb-check.sh`와 같은 파일이다(sha256 `0c97795d…`). 마찬가지로 `locate.c`, `notify.c`, 패치도 작업공간의 파일과 같다.

`run.sh`는 버리는 격리 컨테이너나 임시 시험 게스트에서만 실행한다. 자체 Xvfb `:77`을 띄우고, 그 화면의 포인터를 움직이며, 끝날 때 자기 prefix에 `wineserver -k`를 실행한다. `:77`이 이미 쓰이고 있으면 exit 2로 멈춘다. 출력 경로는 아직 없는 경로여야 한다.

아래는 Debian trixie amd64 전용 빈 환경에서 root로 실행하는 절차다. 묶음 디렉터리를 이 환경에 복사한 절대 경로를 `A`로 둔다.

```sh
apt-get update
apt-get install -y --no-install-recommends libx11-6 libxext6 libxrender1 libxrandr2 libxi6 libxcursor1 \
  libxcomposite1 libxfixes3 libxinerama1 libfreetype6 libfontconfig1 libegl1 libgl1 libdrm2 \
  xvfb xdotool imagemagick x11-utils fonts-nanum
A=/root/valve-9e1b158b-nthe-20261214     # 예: 묶음을 복사한 절대 경로
cd "$A"
sha256sum -c SHA256SUMS
# 기존 설치를 덮어쓰지 않는다
[ -e /opt/wine-nthe ] || tar -C / -xzf "$A/wine-nthe-linux-x86_64.tar.gz"
bash ./run.sh /opt/wine-nthe /tmp/nthe-check "$A/notify.exe" "$A/locate.exe"   # 마지막 줄 PASS
```

`/opt/wine-nthe`가 이미 있으면 압축을 풀지 않는다. 그때는 그 설치본이 이 묶음의 것인지 `BUILD-INFO.txt`의 해시로 먼저 확인한다.

빌드부터 다시 하려면 다음 순서로 한다.

1. `$A/BUILD-INFO.txt`의 configure 명령을 따른다.
2. 빌드 의존성은 `build-essential gcc-mingw-w64-x86-64 flex bison autoconf libx11-dev libxext-dev libxrender-dev libxrandr-dev libxi-dev libxcursor-dev libxcomposite-dev libxfixes-dev libxinerama-dev libfreetype-dev libfontconfig-dev libegl-dev libgl-dev libdrm-dev`이다.
3. 생성 파일은 `check.sh --compile`과 같은 방법으로 만든다.
4. `make install` 뒤 위의 i386-unix 보완을 한다.
5. `locate.exe`는 `x86_64-w64-mingw32-gcc -O2 -Wall -o locate.exe test/locate.c`로 만든다.

## Proton Experimental 통합(2026-12-14, FX SteamOS ARM64 VM)

`proton/`에 이 통합에 쓴 최소 파일을 두었다. 결과와 시험 조건은 [계획 문서의 D14](../../docs/superpowers/plans/2026-12-13-motorfest-fx.md)에 있다.

- `sdk-build.sh` · 공식 steamrt4 SDK 컨테이너 안에서 Proton `experimental_11.0`이 고정한 Wine `9e1b158b`를 빌드한다. Proton 공개 빌드 설정을 참고했고, 일부 타깃만 빌드한다. 패치 전후로 다른 파일 6개를 `changed.txt`에 적는다. 그중 4개(`ntdll.so`, `win32u.so`, `user32.dll`, `wow64win.dll`)는 별도 비교로 골랐다. 나머지 2개는 PE 체크섬과 빌드 ID만 다르다.
- `nt-guest.sh` · 게스트 Konsole에서 실행한다. `install`은 공식 x86-64 Experimental을 `compatibilitytools.d/proton_exp_nthe`로 복사한 뒤 그 4개 파일만 바꾼다. `summary`는 본문 원문 없이 제목, 허용 구절 일치 여부, 종료 수치만 요약한다.
- `fx-run.sh` · 사본 디스크와 앱 사본으로 FX를 띄운다. 과거 입력 시험 도구는 배포에서 제외했다. [이용 조건](../../docs/terms.md#한국어-요약)을 확인한다.

결과는 다음과 같다. 합성 `notify.exe`는 Steam Play로 실행하지 않았다. Konsole에서 FEX → SLR 4.0 → 도구 `proton`을 직접 실행했고, 상자 표시, rc 0, stub FIXME 0줄을 보였다. 실제 게임은 Steam Play에서 이 도구를 지정해 실행했다. 이때 게임 자체 오류창 `Error at hooking API "NtProtectVirtualMemory"`가 떴다.

## SteamOS에서 x86-64 Proton과 ARM64 환경 분리 (D18)

같은 게임의 Proton을 바꾸면 두 아키텍처의 prefix 버전이 같아도 Windows용 런타임 DLL이 호환되지 않을 수 있다. D5·D6에서 ARM64 `msvcp140.dll`과 `vcruntime140.dll`이 남아 x86-64 로더가 `c000007b`를 기록했다.

시험용 SteamOS 디스크 사본에서만 다음과 같이 사용한다. 기본 Steam 라이브러리에 공식 x86-64 Proton Experimental, Steam Linux Runtime 4.0 x86-64(4183110), FEX가 설치된 조건이다.

1. 데스크톱 모드에서 [x64-fex.sh](proton/x64-fex.sh)를 놓은 폴더로 이동해 `bash x64-fex.sh --install`을 실행한다. 같은 이름의 도구가 이미 있으면 덮어쓰지 않는다.
2. 게임 모드로 돌아가 해당 게임의 속성 → 호환성에서 **FX x64 FEX (isolated Experimental)** 을 선택한다. 기존 ARM64 디렉터리와 별개로 `steamapps/compatdata/<appid>-fx-x64`에 새 환경을 만든다. 처음 실행하면 런타임 재설치나 계정 인증이 필요할 수 있다. 기존 저장 파일이나 로그인 정보는 복사하지 않는다.
3. 원래 설정으로 돌아가려면 해당 게임의 호환성 선택을 원래대로 복원한다. 별도 환경은 다음 시험에 재사용할 수 있도록 남는다.

설치 시 공식 `toolmanifest.vdf`를 복사하고 실행 시 변경 여부를 확인한다. Steam이 호출하는 모든 동작에 같은 데이터 디렉터리를 지정하고 설치된 공식 `proton`에 인자를 그대로 전달한다. D14의 알림 패치나 DLL 교체가 필요하지 않다. 이 도구는 초기 로드 단계의 아키텍처 혼용을 방지한다. 게임의 후속 종료나 온라인 호환성을 해결한다는 의미는 아니다.

모의 검사는 `bash work/wine/test/x64-fex.sh`로 실행한다. 실제 [x86-64 검사 프로그램](test/x64-fex.c)은 다음과 같이 빌드한다.

```bash
x86_64-w64-mingw32-gcc -O2 -Wall -Wextra -Werror -o probe.exe work/wine/test/x64-fex.c -lntdll
```

SteamOS 시험 사본에 `probe.exe`와 [x64-fex-probe.sh](test/x64-fex-probe.sh)를 같은 폴더에 놓고 해당 폴더의 Konsole에서 `bash x64-fex-probe.sh stock`을 실행한다. D19 사본에만 설치한 알림용 `fx_x64_notice`와 비교할 때는 `bash x64-fex-probe.sh notice`를 별도로 실행한다. 각 실행은 게임과 분리된 새 `~/fx-check.*`에 시험용 prefix를 남긴다. 로그는 게스트의 tmpfs에만 쓴다.

D18 첫 실행에서는 반환값이 0이어도 출력 표식이 없었다. D20에서는 초기화 직후 다시 실행하면 FEXServer 연결 실패로 두 번째 로그가 생기지 않았다. 검사기는 `waitforexitandrun` 후 15초를 기다린 다음 `runinprefix` 로그에서 다음 7개 값을 중복 없이 모두 확인한다. 로그가 비어 있거나 없으면 종료값 2로 중단한다. 15초는 이 시험에서 성공한 대기 시간이고 일반적인 최소 시간은 확인하지 않았다.

- `dll0`, `dll1`, `dll2`는 차례로 세 Visual C++ DLL의 로드 오류 번호다.
- `pagesize`는 Windows가 보고한 페이지 크기다. `native`와 `restore`는 자체 비실행 데이터의 읽기 전용 설정과 복원에 대한 `NtProtectVirtualMemory` 반환값이다.
- `result`의 비트는 DLL 로드(1·2·4), 일반 보호 변경(8), 할당·해제(16), 경계 두 페이지 보호(32), 복원(64), 미커밋 페이지를 포함한 변경 거부와 기존 페이지 보존(128)에 대응한다. 전부 통과하면 0이다.

메모리 검사는 자체 할당한 비실행 데이터에 한정한다. [Microsoft의 VirtualProtect 문서](https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualprotect)에 따라 경계를 걸친 두 페이지와 미커밋 페이지가 포함된 실패 조건을 구분한다. [D20 비교 시험](../../docs/superpowers/plans/2026-12-13-motorfest-fx.md#d20)은 게임 실행 파일, API 후킹, 온라인 접속을 시험하지 않는다. 게임에서 실제로 관찰한 오류는 [D19 기록](../../docs/superpowers/plans/2026-12-13-motorfest-fx.md#d19)에 있다.

<a id="motorfest-x64"></a>

### 모터페스트의 타이틀 진입 설정 (D31~D33)

[D31·D32 비교](../../docs/superpowers/plans/2026-12-13-motorfest-fx.md#d31)에서 FX 1.11.1 개발용 실행 파일, MoltenVK a493a37d, 24GiB 게스트와 분리된 x86-64 환경을 썼다. 설정 변경 뒤 타이틀에 도달했고 Return 입력 뒤 5분 이상 로딩을 관찰했다. [D33](../../docs/superpowers/plans/2026-12-13-motorfest-fx.md#d33)에서는 진단용 Wine 패치와 로그 옵션을 빼고 공식 x86-64 Proton Experimental로 타이틀 도달을 다시 확인했다. 로그인 성공과 주행은 확인하지 못했다.

D18에서 만든 **FX x64 FEX (isolated Experimental)** 을 선택하고 해당 게임의 실행 옵션을 아래 한 줄로 설정한다. 기존 값은 먼저 보존하고 시험 뒤 복원한다.

```text
vk_x11_override_min_image_count=3 vk_x11_strict_image_count=true FEX_SMCCHECKS=full %command%
```

두 Mesa 옵션은 [X11 표면의 최소 이미지 수](https://gitlab.freedesktop.org/mesa/mesa/-/blob/4cf0989083d25b92d02c6fef2bed934ad77b4ecd/src/vulkan/wsi/wsi_common_x11.c#L738-765)를 3으로 지정하고 [요청한 수를 추가로 늘리는 동작](https://gitlab.freedesktop.org/mesa/mesa/-/blob/4cf0989083d25b92d02c6fef2bed934ad77b4ecd/src/vulkan/wsi/wsi_common_x11.c#L3140-3152)을 제한한다. 모든 교체 체인의 상한이 3으로 고정되지는 않는다. 실제 시험에서도 첫 체인은 4개였고, 오류가 났던 두 번째 체인이 4개에서 3개로 줄었다. 두 옵션 중 하나만으로 충분한지는 미확인이다. 적용 범위는 이 게임의 x86-64 경로로 한정한다.

**타이틀 이후의 한계** · [D34](../../docs/superpowers/plans/2026-12-13-motorfest-fx.md#d34)와 [D35](../../docs/superpowers/plans/2026-12-13-motorfest-fx.md#d35)에서는 시작 문구를 확인하고 Return을 약 1.9초 유지한 뒤 로딩 배경이 약 17분과 12분간 순환했다. 두 번 모두 시험자가 Steam 메뉴에서 종료했다. Ubisoft Connect 오버레이는 로그인 완료의 증거로 쓰지 않는다.

FX의 `STEAMAC_PERF_STATS=1` 기록에서 같은 로딩 구간의 `flush`와 `shown` 수, `replaced`, `lat`를 함께 확인한다. 두 실행 모두 화면 수가 일치했고 표시 전 교체가 없었다. 게스트가 새 화면을 보내는 간격이 이미 1초를 넘었다. [별도 계산 시험](../../docs/superpowers/plans/2026-12-13-motorfest-fx.md#d35)에서 `full`의 큰 비용을 확인했다. [다중 블록 번역 해제](../../docs/superpowers/plans/2026-12-13-motorfest-fx.md#d36)도 이 계산을 더 느리게 해 위 실행 옵션에 추가하지 않았다. 게임에서 같은 로딩 구간까지 도달하는 기본값 대조군은 확보하지 못했다.

### 5 vCPU 로딩 비교 (D39)

48GiB Mac에서 사용한 [D39](../../docs/superpowers/plans/2026-12-13-motorfest-fx.md#d39) 환경을 재현하려면 기존 개발용 단독 실행 파일과 별도의 시험 디스크 사본을 쓴다. 위의 Steam 호환 도구와 실행 옵션은 게스트에서 따로 지정한다.

```sh
FX_MOTORFEST_TRIAL=1 STEAMAC_PERF_STATS=1 bash work/wine/proton/fx-dev-run.sh "$TRIAL_DIR" "$DEV_BIN" moltenvk
```

이 명령은 해당 부팅에만 5 vCPU와 메모리 24GiB를 지정한다. `FX_MOTORFEST_TRIAL`을 생략하면 기존 FX 설정을 따른다. 메모리 압력과 타이틀 입력 시점이 달라 CPU 수의 효과는 확정하지 못했다.

### FEX의 ARM64 검사 비용 측정

[실험용 패치](../fex/arm64-crc-loads.patch)는 [FEX-2612.1의 ValidateCode](https://github.com/FEX-Emu/FEX/blob/FEX-2612.1/FEXCore/Source/Interface/Core/JIT/BranchOps.cpp#L326-L374)에서 주소 복사 명령을 하나 줄인다. 원래 주소에서 고정 오프셋으로 읽고, 읽기 순서와 크기, CRC 계산, 결과 판정과 무효화 처리는 유지한다. [검사를 생성하는 조건](https://github.com/FEX-Emu/FEX/blob/FEX-2612.1/FEXCore/Source/Interface/Core/Core.cpp#L647-L666)도 유지한다.

Apple silicon Mac에서 아래 명령은 로컬 FEX 소스와 [fmt 헤더](https://github.com/fmtlib/fmt/tree/c07e2aa4b130b4fd359a1c6455a5201b17af01fa/include)를 읽는다. 패치는 임시 사본에만 적용한다. Steam 설치본과 게임 실행 옵션에는 영향이 없다.

```sh
python3 -IB work/fex/check.py "$FEX_SOURCE" "$FMT_INCLUDE"
```

기존 코드와 수정 코드에서 CRC 생성 부분을 추출해 FEX의 ARM 명령 생성기로 컴파일한다. [모터페스트 시험](../../docs/superpowers/plans/2026-12-16-motorfest-driving.md)에서 묶는 길이에 맞춰 1~64바이트를 페이지 안의 모든 위치에서 읽어 독립 계산값과 대조한다. 양쪽 페이지는 접근을 막아 경계 밖 읽기를 검사한다. 시간은 0으로 채운 입력에서 1~9바이트와 1~15바이트를 균등하게 반복해 잰다. 한 바퀴에 검사 135개 또는 17,280개를 배치하고 총 검사 수는 동일하게 맞춘다. 예열 뒤 실행 순서를 번갈아 바꿔 21쌍의 시간 단축률 중앙값을 보고한다. 이 수치에는 전체 FEX 번역기, Steam, 게임 실행 비용이 포함되지 않는다.

### Linux ARM64 빌드와 캐시 격리 (D41~D42)

[D41 기록](../../docs/superpowers/plans/2026-12-13-motorfest-fx.md#d41)의 Debian ARM64 컨테이너에서 FEX-2612.1과 해당 커밋의 서브모듈을 준비했다. 다음은 격리한 작업 디렉터리에서 `src`를 원본 소스 사본으로 두고 사용한 빌드 조건이다. 패치를 적용하기 전에 `out/Bin/FEX`를 대조용으로 보관한다.

```sh
export CC=clang CXX=clang++
cmake -S src -B out -G Ninja -DCMAKE_BUILD_TYPE=Release \
  -DBUILD_STEAM_SUPPORT=True -DENABLE_LTO=False -DENABLE_ASSERTIONS=False \
  -DBUILD_THUNKS=False -DBUILD_FEXCONFIG=False -DBUILD_TESTING=False \
  -DENABLE_CLANG_THUNKS=True -DUSE_LINKER=lld -DCMAKE_INSTALL_PREFIX=/usr \
  -DTUNE_ARCH=armv8.2-a -DTUNE_CPU=none -DRANGES_NATIVE=OFF \
  -DENABLE_OFFLINE_TELEMETRY=False -DENABLE_CCACHE=False \
  -DCMAKE_CXX_COMPILER_CLANG_SCAN_DEPS=/usr/bin/clang-scan-deps-19
ninja -C out -j5 FEX FEXServer FEXGetConfig FEXCompatTool FEXServerManager
```

수정할 때는 새 빌드를 원본과 같은 옵션으로 컴파일한다. 이 명령은 현재 작업 디렉터리에 패치 파일이 있고 `src`는 독립 사본일 때 사용한다.

```sh
(cd src && git apply --check ../arm64-crc-loads.patch && git apply ../arm64-crc-loads.patch) &&
  ninja -C out -j5 FEX FEXServer FEXGetConfig
```

**빌드 간 캐시를 분리한다.** [FEX의 경로 생성 코드](https://github.com/FEX-Emu/FEX/blob/FEX-2612.1/FEXCore/Source/Interface/Core/DiskCache.cpp#L433-L449)는 설정값 뒤에 머신 식별자를 바로 붙인다. `FEX_DISKCACHEPATH`에는 게스트에서 해당 빌드 전용으로 만든 빈 디렉터리의 절대 경로를 마지막 `/`까지 넣는다. 기존 캐시를 지우지 않는다. [D42](../../docs/superpowers/plans/2026-12-13-motorfest-fx.md#d42)에서는 이 옵션을 D33의 두 Mesa 옵션과 `FEX_SMCCHECKS=full` 앞에 추가했다. 일반 설치본에는 적용하지 않았다.

### 모터페스트 시작 단계의 FEX 설정 (D25~D30)

[D26](../../docs/superpowers/plans/2026-12-13-motorfest-fx.md#d26)과 [D30](../../docs/superpowers/plans/2026-12-13-motorfest-fx.md#d30)에서 공식 x86-64 Proton Experimental로 기존 오류 지점을 지나 파이프라인 캐시 화면에 도달했다. **그 뒤 Vulkan 오류가 발생해 타이틀과 로그인은 확인하지 못했다.** 시험에는 FX 1.11.1 단독 개발 실행 파일, 수정 MoltenVK a493a37d와 게임 빌드 25268546을 썼다.

기존의 객체 형식 오류를 재현할 때 사용한 D30의 비교 조건은 다음과 같다.

```text
FEX_SMCCHECKS=full %command%
```

D30에서는 위 한 줄만 사용했다. [FEX의 full 설정](https://github.com/FEX-Emu/FEX/blob/FEX-2612.1/FEXCore/Source/Interface/Config/Config.json.in#L593-L605)은 번역한 코드의 변경 여부를 매번 검사해 속도가 느려질 수 있다. 게임과 보호 모듈은 그대로 둔다. 시험을 마치면 해당 게임의 실행 옵션과 호환 도구를 이전 값으로 복원한다.

[D25~D29 기록](../../docs/superpowers/plans/2026-12-13-motorfest-fx.md#d25)에 나온 Mesa의 `no_multi_ring`과 `no_async_image_create`는 Vulkan 오류를 해결하지 못했다. 16GiB 게스트에서 한 번 메모리 부족 종료가 있었고 24GiB에서도 `vkCreateImageView` 객체 유형 오류가 반복됐다. 이 설정은 기본 ARM64 Proton의 로그인 오류에 대해 검증하지 않았다.

### 이미지 뷰의 입력 확인 (D31)

[image-diagnostics.patch](image-diagnostics.patch)는 Valve Wine `9e1b158b`의 64비트 `winevulkan` 진단용이다. 별도 소스 트리에서 다른 진단 패치 없이 적용하고 `dlls/winevulkan/make_vulkan -x vk.xml -X video.xml`로 코드를 다시 생성한 뒤, [SDK 빌드](proton/sdk-build.sh)와 같은 설정으로 `make -C obj dlls/winevulkan/winevulkan.so`를 실행한다. 실제 시험에서는 분리한 x86-64 Experimental 사본의 `files/lib/wine/x86_64-unix/winevulkan.so`만 교체했다.

- [vulkan-reset.c](../vulkan-reset.c)를 `-DFX_IMAGE_PROBE`와 Vulkan 헤더로 x86-64 Windows용 `probe.exe`로 빌드하면 이미지 8개와 뷰 16개를 생성하고 해제한다. 실행 후 `probe.exe.out`의 `D31-IMAGE-OK`와 아래 집계기의 `probe` 모드를 함께 확인한다.
- 새 비공개 tmpfs 디렉터리를 `PROTON_LOG_DIR`로 지정하고 `PROTON_LOG=1 WINEDEBUG=-all,+timestamp,+pid,+loaddll,+fximg`를 추가한다. `fximg`는 실제 핸들 대신 일련번호를 기록한다. 일반 Proton 헤더와 로더 로그에는 경로와 인수가 포함될 수 있으므로 원문은 공유하지 않는다.
- [집계기](test/image-events.py)의 `--selftest`로 파기, 재사용, 장치 구분, 뷰를 이미지로 사용한 입력과 불완전한 기록의 거부를 확인한다. 실제 기록은 `python3 -IB work/wine/test/image-events.py game "$LOG"`로 읽는다. 마지막 출력의 D는 장치, X는 대상, R은 관련 객체다. SWAP의 R은 교체 체인, BUILT의 R은 뷰가 참조한 이미지다.
- VIEW에서 직전까지 살아 있는 이미지나 교체 체인 이미지가 입력인지 확인한다. BUILT는 호출자가 성공을 돌려받았다는 뜻이다. 비동기 호스트의 처리 결과는 별도로 확인한다. 로그 순서는 관찰 시점 기준이며 스레드 간 실제 처리 순서를 보장하지 않는다. Wine 내부에서 직접 드라이버를 부르는 경로나 다른 Vulkan 계층은 집계 범위 밖이다.

## 서비스 알림 출처와 반환값 진단 (D23)

[notify-diagnostics.patch](notify-diagnostics.patch)는 `9e1b158b`에 기존 `nt-raise-hard-error.patch`를 적용한 **뒤** 추가한다. 기본 패치와 `check.sh`는 그대로 쓸 수 있다. SDK 시험에서는 기존 빌드 트리를 복제해 두 번째 패치를 적용하고 `dlls/ntdll/ntdll.so`와 `dlls/user32/x86_64-windows/user32.dll`을 다시 빌드했다. [실게임 기록](../../docs/superpowers/plans/2026-12-13-motorfest-fx.md#d23)에 시험 환경과 결과가 있다.

`WINEDEBUG=-all,+timestamp,+pid,+notifydiag`로 켠다. 새 채널은 주소, 인수, 경로, 알림 문자열을 출력하지 않는다. 별도 채널인 `+harderror`는 본문을 출력하므로 이 진단에는 필요 없다. 호출마다 한 줄을 쓰므로 짧은 진단에만 사용한다.

- `service`는 Unix 쪽 `NtRaiseHardError`가 서비스 알림을 받은 시점과 상태값이다.
- `reporter`는 user32가 알림을 표시하기 전에 공개 Win32 API로 최대 8개 프레임을 확인한 결과다. 알림 전달 과정의 user32와 ntdll을 지나 처음 식별한 모듈이 주 실행 이미지이면 `image`, 다른 모듈이면 `library`, 경계를 확인하지 못하면 `unknown`이다. 알림을 전달한 공통 오류 처리기도 이 위치에 올 수 있다.
- `protect`는 Wine의 Unix 쪽 `NtProtectVirtualMemory` 네 반환 경로에서 기록하는 NTSTATUS다. 알림 이전에 기록한 반환값을 PID와 TID별로 구분한다. 정상 반환도 특정 작업과의 관련성을 증명하지 않는다. 대상 주소나 요청 목적은 수집하지 않는다.

### 합성 검사

두 패치를 적용한 x86-64 Wine과 화면이 있는 격리된 테스트 환경에서 실행한다. `wine`은 시험 빌드를 가리키고 `WINEPREFIX`는 초기화된 시험용 디렉터리여야 한다. 다음은 `work/wine`에서 시작한다.

```bash
set -eu
src=$PWD/test
out=$(mktemp -d)
cd "$out"
x86_64-w64-mingw32-gcc -O2 -Wall -Wextra -Werror -DDIAG_DLL -shared \
  "$src/notify-diag.c" -o diag-test.dll -Wl,--out-implib,diag.a
x86_64-w64-mingw32-gcc -O2 -Wall -Wextra -Werror "$src/notify-diag.c" diag.a -o probe.exe
WINEDEBUG=-all,+timestamp,+pid,+notifydiag timeout 80 wine ./probe.exe >test.log 2>&1
awk -f "$src/notify-diag.awk" test.log
```

검사기는 자체 비실행 페이지의 예약 상태에서 거절, 커밋 뒤 성공을 확인한다. 이어 EXE와 DLL에서 같은 합성 알림을 한 번씩 보내고 자신의 시험 창만 닫는다. `notifydiag PASS`는 같은 스레드에서 거절과 성공이 기록되고 두 알림이 순서대로 `image`와 `library`로 구분됐다는 뜻이다. 실제 게임에서는 이 검사기를 실행하지 않는다.

## 기존 Wine 알림 패치에서 확인하지 못한 범위

- **실행 환경** · 맥 기록 시점에는 실제 실행을 하지 못했다. 이후 위 Linux 검증에서 창 표시, 실제 클릭, 응답, 콜백 경계를 확인했다. 다만 이 검증은 QEMU TCG 에뮬레이션 위의 x86-64 커널이다. 실제 x86-64 하드웨어나 KVM에서는 실행하지 않았다.
- **검증 범위** · 실제로 실행한 스타일은 `MB_OK` 한 종류의 정상 경로뿐이다. 다른 버튼 스타일과 거부 경로는 합성 테스트로만 확인했다. 수정 전 Wine과 나란히 실제로 실행해 비교하지도 않았다.
- **빌드 구성의 제한** · 이 빌드는 64비트 전용이라 wow64·32비트 구성요소가 없다. 또 다음을 빼고 configure했다.
  - Vulkan, OpenCL
  - 오디오: ALSA, PulseAudio, OSS
  - 미디어·네트워크 계열: GStreamer, FFmpeg, GnuTLS
  - 그 밖의 장치 지원
  - 번역 파일(gettext 없음)

  따라서 알림 표시 이외의 기능 검증에는 맞지 않는다.
- **범위 밖** · wow64(32비트) 프로세스는 기존 stub을 유지한다. 위 Linux 검증은 Proton 전체 빌드와 실제 게임을 다루지 않았다(Proton 통합과 게임 확인은 위 절 참조).
