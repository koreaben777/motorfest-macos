// FX 창 전용 유지 키 입력: 지정 steamac-vm 프로세스에만 keyDown → 유지 → keyUp을 보낸다.
// 사용: keyhold <pid> <예상 실행 파일 경로> <macOS 키코드> <유지 ms 1-2000> | keyhold --idle
// 전제: 대상이 최전면 앱이고 하드웨어 입력이 15초 이상 없을 때만 누른다.
// 유지 중 사용자 입력·포커스 변경·신호가 오면 즉시 같은 키만 뗀다.
import AppKit
import CoreGraphics

// kCGAnyInputEventType(~0): 하드웨어 입력 기준 유휴 초. ioreg HIDIdleTime과 일치함을 확인했다.
let anyInput = CGEventType(rawValue: ~0)!
func idle() -> Double {
    CGEventSource.secondsSinceLastEventType(.hidSystemState, eventType: anyInput)
}
// 합성 keyDown을 유지하면 약 0.4~0.7초 뒤 any-input 유휴가 0이 된다(자기 프로세스 대상 재현으로 확인).
// 유지 중 사람 조작은 키보드·마우스 유형별 하드웨어 유휴로 판정한다(합성 입력으로는 줄지 않음을 확인).
let human: [CGEventType] = [.keyDown, .keyUp, .flagsChanged, .mouseMoved, .leftMouseDown, .rightMouseDown, .otherMouseDown,
                            .leftMouseDragged, .rightMouseDragged, .scrollWheel]
func humanIdle() -> Double { human.map { CGEventSource.secondsSinceLastEventType(.hidSystemState, eventType: $0) }.min()! }
// keyhold --idle: 입력 없이 키보드·마우스 유형별 하드웨어 유휴 초만 출력한다(title-input.py의 입력 후 캡처용).
if CommandLine.arguments.count == 2, CommandLine.arguments[1] == "--idle" { print(Int(humanIdle())); exit(0) }

let a = CommandLine.arguments
guard a.count == 5, let pid = pid_t(a[1]), let code = CGKeyCode(a[3]), let ms = Int(a[4]), (1...2000).contains(ms) else {
    fputs("usage: keyhold PID EXE KEYCODE MS(1-2000)\n", stderr); exit(2)
}
func fail(_ s: String) -> Never { fputs(s + "\n", stderr); exit(1) }
guard let app = NSRunningApplication(processIdentifier: pid), app.executableURL?.path == a[2] else { fail("target is not the expected FX process") }
func front() -> Bool { NSWorkspace.shared.frontmostApplication?.processIdentifier == pid }
guard CGPreflightPostEventAccess() else { fail("no event post permission") }
guard idle() >= 15 else { fail("Host input active") }
guard front() else { fail("FX is not frontmost") }

let src = CGEventSource(stateID: .privateState)
// 이벤트는 미리 만들고, 유지 중(최대 2초)에는 종료 신호를 무시해 해제가 항상 일반 흐름에서 일어나게 한다.
guard let downEv = CGEvent(keyboardEventSource: src, virtualKey: code, keyDown: true),
      let upEv = CGEvent(keyboardEventSource: src, virtualKey: code, keyDown: false) else { fail("event create failed") }
func stamp(_ s: String) { print(ISO8601DateFormatter.string(from: Date(), timeZone: .current, formatOptions: [.withFullTime, .withFractionalSeconds]), s); fflush(stdout) }
for s in [SIGINT, SIGTERM, SIGHUP] { signal(s, SIG_IGN) }

let startIdle = humanIdle()
downEv.postToPid(pid); stamp("down \(code)")
let t0 = Date()
var reason = "held"
while Date().timeIntervalSince(t0) * 1000 < Double(ms) {
    usleep(20_000)
    if humanIdle() < startIdle { reason = "host input"; break }
    if !front() { reason = "focus lost"; break }
}
upEv.postToPid(pid); stamp("up \(code) after \(Int(Date().timeIntervalSince(t0) * 1000)) ms (\(reason))")
stamp("idle any \(Int(idle())) s, keyboard/mouse \(Int(humanIdle())) s")
exit(reason == "held" ? 0 : 1)
