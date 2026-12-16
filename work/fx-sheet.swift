// FX 창의 호스트 시트(게임 프로필 드라이버 재시작 제안)를 접근성으로 읽고, 요청 시 "Not now"만 누른다.
// 사용: fx-sheet <pid> <예상 실행 파일 경로> [press-not-now]
// 게임 화면 덤프에는 시트가 보이지 않으므로, 유지 입력 전 FX 창에 시트가 없는지 이 도구로 확인한다.
// 누르는 대상은 "Restart the VM with"로 시작하는 시트의 "Not now" 버튼뿐이다(사용자 설정은 바꾸지 않음).
import AppKit
import ApplicationServices

let a = CommandLine.arguments
guard a.count >= 3, let pid = pid_t(a[1]) else { fputs("usage: fx-sheet PID EXE [press-not-now]\n", stderr); exit(2) }
guard NSRunningApplication(processIdentifier: pid)?.executableURL?.path == a[2] else { fputs("target is not the expected FX process\n", stderr); exit(1) }
guard AXIsProcessTrusted() else { fputs("no accessibility permission\n", stderr); exit(1) }

func attr(_ e: AXUIElement, _ name: String) -> AnyObject? {
    var v: AnyObject?
    return AXUIElementCopyAttributeValue(e, name as CFString, &v) == .success ? v : nil
}
func children(_ e: AXUIElement) -> [AXUIElement] { attr(e, kAXChildrenAttribute) as? [AXUIElement] ?? [] }
func role(_ e: AXUIElement) -> String { attr(e, kAXRoleAttribute) as? String ?? "" }
func texts(_ e: AXUIElement, depth: Int = 0) -> [String] {
    guard depth < 6 else { return [] }
    var out: [String] = []
    if role(e) == kAXStaticTextRole, let v = attr(e, kAXValueAttribute) as? String { out.append(v) }
    for c in children(e) { out += texts(c, depth: depth + 1) }
    return out
}
func buttons(_ e: AXUIElement, depth: Int = 0) -> [AXUIElement] {
    guard depth < 6 else { return [] }
    return (role(e) == kAXButtonRole ? [e] : []) + children(e).flatMap { buttons($0, depth: depth + 1) }
}

// 창 목록과 창 바로 아래 자식·역할은 조회에 실패하면 중단한다(실패를 "시트 없음"으로 오인하지 않기 위해).
func must(_ e: AXUIElement, _ name: String) -> AnyObject {
    guard let v = attr(e, name) else { fputs("accessibility query failed: \(name)\n", stderr); exit(1) }
    return v
}
let app = AXUIElementCreateApplication(pid)
guard let windows = must(app, kAXWindowsAttribute) as? [AXUIElement] else { fputs("accessibility query failed: windows\n", stderr); exit(1) }
var sheets: [AXUIElement] = []
for w in windows {
    guard let kids = must(w, kAXChildrenAttribute) as? [AXUIElement] else { fputs("accessibility query failed: children\n", stderr); exit(1) }
    for k in kids {
        guard let r = must(k, kAXRoleAttribute) as? String, !r.isEmpty else { fputs("accessibility query failed: role\n", stderr); exit(1) }
        if r == "AXSheet" { sheets.append(k) }
    }
}
print("windows \(windows.count), sheets \(sheets.count)")
// 시트 본문은 출력하지 않는다. 드라이버 재시작 시트인지 여부만 남긴다.
for s in sheets {
    print("sheet:", texts(s).first?.hasPrefix("Restart the VM with") == true ? "driver-restart" : "other")
}
guard a.count > 3, a[3] == "press-not-now" else { exit(0) }
guard sheets.count == 1, let s = sheets.first, texts(s).first?.hasPrefix("Restart the VM with") == true,
      let b = buttons(s).first(where: { attr($0, kAXTitleAttribute) as? String == "Not now" }) else {
    fputs("no single driver-restart sheet with Not now\n", stderr); exit(1)
}
guard CGEventSource.secondsSinceLastEventType(.hidSystemState, eventType: CGEventType(rawValue: ~0)!) >= 15 else {
    fputs("Host input active\n", stderr); exit(1)
}
let r = AXUIElementPerformAction(b, kAXPressAction as CFString)
print("pressed Not now:", r == .success ? "ok" : "error \(r.rawValue)")
exit(r == .success ? 0 : 1)
