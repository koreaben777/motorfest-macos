# Compatibility research and permitted use

[English guide](../README.md) · [한국어 안내](../README.ko.md) · [한국어 요약](#한국어-요약)

This independent project records experiments with a locally installed SteamOS guest, CPU translation and graphics conversion. It has no confirmed authorization from Ubisoft or Valve for this particular configuration. A successful test establishes only what ran on the test machine.

## Before using or distributing this work

- **Check the terms for your region and edition.** The [Steam listing](https://store.steampowered.com/app/2698940/The_Crew_Motorfest/) links to the [game EULA](https://store.steampowered.com/eula/2698940_eula_1). Sections 1.1–1.3 cover personal use and restrict copying, reverse engineering, game scripts, macros and alternative access methods. Owning the game does not grant permission to distribute its files.
- **Verify permission for the environment.** [Ubisoft terms, §§7.3.4–7.3.5](https://www.ubisoft.com/legal/documents/termsofuse/en-US) address unfair advantages and unauthorized emulators and alternative launchers. FX boots a local VM and FEX translates CPU instructions. The setup still uses Steam and Ubisoft Connect. The cited terms do not expressly resolve how Ubisoft classifies this combination. If permission is unclear, pause use and distribution and ask [Ubisoft Support](https://www.ubisoft.com/en-us/help/game/the-crew-motorfest).
- **Use manual controls.** [Steam Subscriber Agreement, §§2 and 4](https://store.steampowered.com/subscriber_agreement/) restricts unauthorized process control and automated interaction. Do not automate inputs, play, progression or rewards. Keep account checks, DRM and anti-cheat intact. Stop if a service rejects the environment. Violations may result in account restrictions or loss of access.
- **Check the exit behavior.** New installations use manual exit. Older guest installations may still include a helper that can terminate a remaining Ubisoft Connect process after the game exits. This may interrupt pending writes. Permission for this process interaction has not been verified. Do not assume that waiting for synchronization resolves the terms issue.
- **Keep licensed content private.** Do not upload the game, launchers, runtime packages, VM images, account data, raw logs or unredacted captures to issues, forks or releases. Share redacted measurements and minimal original examples. Earlier experiment logs describe past tests, including automated input. They are not authorization to repeat them.

## Names and rights

The Crew and Ubisoft are trademarks of Ubisoft Entertainment. Steam and SteamOS are trademarks of Valve Corporation. Apple, Mac, macOS and Xcode are trademarks of Apple Inc. Windows is a trademark of Microsoft Corporation. Other marks belong to their owners. These names identify the software and hardware tested. The [cover](coast.svg) and [measurement chart](free-drive.svg) are original project graphics.

This project is independent of Ubisoft, Valve, Apple and Microsoft. None of these companies sponsors, endorses or provides support for it. The [MIT license](../LICENSE) covers original project work subject to the [third-party notices](../THIRD_PARTY_NOTICES.md). It grants no rights to third-party marks, games or services. The service terms summarized here do not add restrictions to the MIT license.

## 한국어 요약

이 프로젝트는 개인 환경에서 진행한 호환성 시험 기록입니다. Ubisoft나 Valve가 이 구성을 승인했다는 근거는 확인하지 못했습니다. 시험 성공은 서비스 이용이나 도구 배포 허가를 의미하지 않습니다.

- [게임 EULA](https://store.steampowered.com/eula/2698940_eula_1) 1.1~1.3조와 [Ubisoft 한국어 EULA](https://www.ubisoft.com/legal/documents/eula/ko-KR)는 개인 이용 범위와 복제, 역설계, 게임용 스크립트·매크로, 대체 이용 방식에 관한 제한을 설명합니다.
- [Ubisoft 한국어 약관](https://www.ubisoft.com/legal/documents/termsofuse/ko-KR) 7.3.4~7.3.5조는 부당한 이점과 미승인 에뮬레이터·대체 런처의 제작, 제공, 사용을 다룹니다. FX 가상 머신과 FEX 명령어 변환을 함께 쓰는 구성에 대한 명시적 판단은 확인하지 못했습니다. 허가가 불분명하면 이용과 배포를 보류하고 [Ubisoft 지원](https://www.ubisoft.com/ko-kr/help)에 확인하세요.
- [Steam 구독 계약](https://store.steampowered.com/subscriber_agreement/?l=koreana) 2조와 4조는 무단 프로세스 제어와 자동 상호작용을 제한합니다. 플레이와 입력은 직접 수행하세요. 인증·DRM·안티치트를 변경하거나 우회하지 마세요. 서비스가 실행을 거부하면 중단하세요. 위반 시 계정이나 이용 권한이 제한될 수 있습니다.
- 새 설치에서는 직접 종료합니다. 이전 설치에 남아 있는 종료 도구는 게임 종료 뒤 남은 Ubisoft Connect 프로세스를 강제 종료할 수 있습니다. 저장 손실 위험이 있고, 이 제어 방식의 허용 여부도 확인되지 않았습니다. 과거 자동 입력 시험 기록은 재현을 권장하는 안내가 아닙니다.
- 게임·런처 파일, VM 이미지, 계정 정보, 원본 로그와 민감 정보가 보이는 화면은 공유하지 마세요. 제품명은 시험 대상을 식별하기 위해 사용했습니다. 각 상표는 해당 권리자에게 귀속됩니다. 이 프로젝트는 각 회사와 제휴 관계가 없으며 후원·승인·지원을 받지 않습니다. 서비스 약관 안내는 자체 코드의 MIT 라이선스를 변경하지 않습니다.
