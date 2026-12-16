#!/bin/bash
# D17: SteamOS 데스크톱 Konsole에서 읽기 전용 반입 디스크로부터 실행한다. 출력은 "NT " 줄(이름·숫자·유형)만 쓴다.
# 계정·토큰·로그 원문·홈 경로는 출력하지 않는다. 보호 모듈을 실행·로드하지 않고, 파일은 읽기(크기·형식·해시)만 한다.
#   state [LABEL] Proton BattlEye Runtime(1161040)·Proton·SLR 매니페스트 숫자, 런타임 파일 형식·SHA256 앞 16자리, 이 게임 호환 도구 지정·prefix 버전
#                LABEL을 주면 전체 SHA256 목록을 /tmp/be17/hash-LABEL에 저장한다(화면에는 출력하지 않음)
#   hashcmp A B  저장한 전체 SHA256 목록 둘이 같은지와 다른 줄 수만 출력한다
#   slr          SLR 4.0 ARM64 공식 진입점(run 또는 _v2-entry-point) 안에서 런타임 경로의 존재·읽기 가능 여부만 본다
#   logdir       /tmp(tmpfs)에 새 700 폴더 /tmp/be17과 r1·r2를 만든다
#   summary F    Proton 로그 F에서 헤더 버전, beclient 관련 줄의 함수·실패 유형별 개수와 첫 시각, err 개수만 출력한다
set -uo pipefail
S="$HOME/.local/share/Steam"; A="$S/steamapps"; C="$A/common"; L=/tmp/be17
say() { printf 'NT %s\n' "$*"; }
clean() { tr -cd '[:alnum:] ()._+-' <<<"$1"; }
acf() {   # 허용한 숫자·이름 키만 (LastOwner 등 계정 키는 출력하지 않는다)
    python3 -I - "$1" <<'EOF'
import re, sys
t = open(sys.argv[1], errors='replace').read()
keep = ('appid', 'name', 'installdir', 'StateFlags', 'buildid', 'LastUpdated', 'UpdateResult', 'SizeOnDisk',
        'TargetBuildID', 'BytesToDownload', 'BytesDownloaded', 'BytesToStage', 'BytesStaged', 'AutoUpdateBehavior')
out = []
for k in keep:
    m = re.search(r'"%s"\s+"([^"]*)"' % k, t)
    if m: out.append('%s=%s' % (k, re.sub(r'[^A-Za-z0-9 ()._+-]', '', m.group(1))[:60]))
dep = re.findall(r'"(\d+)"\s*\{\s*"manifest"\s+"(\d+)"\s*"size"\s+"(\d+)"', t)
out += ['depot %s manifest %s size %s' % d for d in dep]
print('NT acf ' + ' | '.join(out))
EOF
}
case "${1:-}" in
state)
    say "date $(date '+%F %T %z') tmp $(stat -f -c %T /tmp)"
    m="$A/appmanifest_1161040.acf"
    [[ -f $m ]] && acf "$m" || say "no appmanifest_1161040"
    be=$(sed -n 's/.*"installdir"[[:space:]]*"\([^"]*\)".*/\1/p' "$m" 2>/dev/null | head -1)
    B="$C/$be"; say "be dir [$(clean "$be")] exists $([[ -n $be && -d $B ]] && echo 1 || echo 0)"
    hl=; [[ -n ${2:-} ]] && { [[ $2 =~ ^[a-z0-9]+$ && -d $L && ! -L $L ]] || { say "bad label or no $L (run logdir first)"; exit 1; }; hl="$L/hash-$2"; [[ ! -e $hl ]] || { say "$hl exists"; exit 1; }; }
    [[ -n $be && -d $B ]] && python3 -I - "$B" "$hl" <<'EOF'
import hashlib, os, struct, sys
root, hl = sys.argv[1], sys.argv[2]
full = []
EM = {0x3e: 'x86-64', 0x03: 'i386', 0xb7: 'aarch64', 0x28: 'arm'}
PM = {0x8664: 'x86-64', 0x14c: 'i386', 0xaa64: 'arm64'}
n = 0
for d, _, fs in sorted(os.walk(root)):
    for f in sorted(fs):
        p = os.path.join(d, f); rel = os.path.relpath(p, root); n += 1
        if os.path.islink(p): print('NT file %s link' % rel); continue
        b = open(p, 'rb').read()
        kind = 'data'
        if b[:4] == b'\x7fELF':
            kind = 'ELF%d %s' % (32 if b[4] == 1 else 64, EM.get(struct.unpack_from('<H', b, 18)[0], 'm?'))
        elif b[:2] == b'MZ' and len(b) > 0x40:
            o = struct.unpack_from('<I', b, 0x3c)[0]
            if b[o:o + 4] == b'PE\0\0': kind = 'PE %s' % PM.get(struct.unpack_from('<H', b, o + 4)[0], 'm?')
        h = hashlib.sha256(b).hexdigest(); full.append('%s %d %s' % (h, len(b), rel))
        print('NT file %s %d %s sha256[:16] %s' % (rel, len(b), kind, h[:16]))
print('NT be files %d' % n)
if hl:
    fd = os.open(hl, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as o: o.write('\n'.join(full) + '\n')
    print('NT saved full sha256 list (%d entries)' % len(full))
EOF
    for m in "$A"/appmanifest_*.acf; do
        grep -qE '"name"[[:space:]]*"(Proton|Steam Linux Runtime)' "$m" || continue
        acf "$m"
        d=$(sed -n 's/.*"installdir"[[:space:]]*"\([^"]*\)".*/\1/p' "$m" | head -1)
        [[ -n $d && -d "$C/$d" ]] || continue
        a=-
        [[ -d "$C/$d/files/lib/wine/x86_64-unix" ]] && a=x86_64-unix
        [[ -d "$C/$d/files/lib/wine/aarch64-unix" ]] && a="$a,aarch64-unix"
        say "  dir v[$(clean "$(head -n1 "$C/$d/version" 2>/dev/null)")] wine-unix $a"
    done
    python3 -I - "$S/config/config.vdf" <<'EOF'
import re, sys
try: t = open(sys.argv[1], errors='replace').read()
except OSError: print('NT compatmap config.vdf unreadable'); sys.exit()
i = t.find('"CompatToolMapping"')
blk = t[i:i + 20000] if i >= 0 else ''
for app in ('0', '2698940'):
    m = re.search(r'"%s"\s*\{\s*"name"\s+"([^"]*)"' % app, blk)
    print('NT compatmap %s [%s]' % (app, re.sub(r'[^A-Za-z0-9 ()._+-]', '', m.group(1)) if m else '(none)'))
EOF
    P="$A/compatdata/2698940"
    say "prefix v[$(clean "$(head -c 60 "$P/version" 2>/dev/null)")]"
    ;;
hashcmp)
    a="$L/hash-${2:?A}"; b="$L/hash-${3:?B}"; [[ -f $a && -f $b ]] || { say "missing list"; exit 1; }
    say "hashcmp full-sha256 identical $(cmp -s "$a" "$b" && echo 1 || echo 0) entries $(wc -l < "$a")/$(wc -l < "$b") differing-lines $(diff "$a" "$b" | grep -c '^[<>]')"
    ;;
slr)
    be=$(sed -n 's/.*"installdir"[[:space:]]*"\([^"]*\)".*/\1/p' "$A/appmanifest_1161040.acf" | head -1)
    B="$C/$be"; [[ -n $be && -d $B ]] || { say "no BattlEye runtime dir"; exit 1; }
    R=
    for d in "$C"/SteamLinuxRuntime_4*; do
        [[ -d $d ]] || continue
        arm=0; compgen -G "$d/*_platform_*/files/lib/aarch64-linux-gnu" >/dev/null && arm=1
        say "slr [$(clean "${d##*/}")] aarch64-platform $arm run $([[ -x $d/run ]] && echo 1 || echo 0) v2 $([[ -x $d/_v2-entry-point ]] && echo 1 || echo 0)"
        [[ $arm == 1 && -z $R ]] && R=$d
    done
    [[ -n $R ]] || { say "no SLR 4.0 ARM64"; exit 1; }
    probe='
        c=0; { [ -d /run/pressure-vessel ] || [ -e /.flatpak-info ]; } && c=1
        echo "NT in-container $c arch $(uname -m)"
        for f; do
            e=0; r=0; [ -e "$f" ] && e=1; [ -r "$f" ] && r=1
            echo "NT in-container ${f##*/v1/} exists $e readable $r size $(stat -c %s "$f" 2>/dev/null || echo -)"
        done'
    set -- "$B/v1/lib64/wine/beclient_x64.so" "$B/v1/lib64/wine/beclient_x64.dll" "$B/v1/lib/wine/beclient.so" "$B/v1/lib/wine/beclient.dll"
    for f; do say "host ${f##*/v1/} exists $([[ -e $f ]] && echo 1 || echo 0) readable $([[ -r $f ]] && echo 1 || echo 0)"; done
    # 게임 실행과 다른 별도 실행이다. rc≠0이거나 컨테이너 표식이 없으면 판정하지 않는다.
    if [[ -x $R/run ]]; then via=run; out=$(timeout 300 "$R/run" -- /bin/sh -c "$probe" sh "$@" 2>/dev/null)
    else via=_v2-entry-point; out=$(timeout 300 "$R/_v2-entry-point" --verb=run -- /bin/sh -c "$probe" sh "$@" 2>/dev/null); fi
    rc=$?
    grep '^NT in-container ' <<<"$out"
    if [[ $rc == 0 ]] && grep -q '^NT in-container 1 ' <<<"$out"; then say "slr via $via rc 0 (separate probe, not the game launch)"
    else say "slr via $via rc $rc INCONCLUSIVE (no verdict)"; fi
    ;;
logdir)
    [[ $(stat -f -c %T /tmp) == tmpfs ]] || { say "/tmp not tmpfs"; exit 1; }
    [[ ! -e $L && ! -L $L ]] || { say "$L exists"; exit 1; }
    mkdir -m 700 "$L" "$L/r1" "$L/r2" && say "logdir $L r1 r2 mode $(stat -c %a "$L" "$L/r1" "$L/r2" | tr '\n' ' ')fs $(stat -f -c %T "$L")"
    ;;
summary)
    F=${2:?log}; [[ -f $F && ! -L $F ]] || { say "no log file"; exit 1; }
    say "log mtime $(date -r "$F" '+%T') size $(stat -c %s "$F")"
    python3 -I - "$F" <<'EOF'
import re, sys
from collections import Counter
lr = re.compile(r'^(\d+\.\d+):([0-9a-f]{4}):([0-9a-f]{4}):(\w+):(\w+):(\w+) ?(.*)$')
TYPES = [('ENOENT', 'No such file or directory'), ('wrong-elf-class', 'wrong ELF class'), ('invalid-elf', 'invalid ELF header'),
         ('cannot-open', 'cannot open shared object'), ('exec-format', 'Exec format error'), ('perm', 'Permission denied')]
total = parsed = errs = 0
hdr, kinds, first, loaded, bert, beall, beparsed = [], Counter(), {}, Counter(), 0, 0, 0
for line in open(sys.argv[1], errors='replace'):
    total += 1
    if line.startswith('Proton: '): hdr.append(re.sub(r'[^A-Za-z0-9 ._-]', '', line[8:])[:60])
    if 'BattlEye Runtime' in line: bert += 1
    if 'beclient' in line.lower(): beall += 1
    m = lr.match(line)
    if not m: continue
    parsed += 1
    t, pid, tid, cls, ch, fn, rest = m.groups()
    if cls == 'err': errs += 1
    low = line.lower()
    if 'beclient' not in low: continue
    beparsed += 1
    so = 'so64' if 'beclient_x64.so' in low else 'so32' if 'beclient.so' in low else 'dll64' if 'beclient_x64' in low else 'dll32' if 'beclient' in low else '?'
    if ch == 'loaddll' and re.search(r'\bLoaded\b', rest):   # 실제 성공 문구만
        k = 'builtin' if 'builtin' in rest else 'native' if 'native' in rest else 'other'
        loaded['%s:%s %s %s' % (ch, fn, so, k)] += 1; continue
    ty = next((n for n, s in TYPES if s in line), 'other')
    key = '%s:%s:%s %s %s' % (cls, ch, fn, so, ty)
    kinds[key] += 1; first.setdefault(key, t)
print('NT lines %d parsed %d err %d%s' % (total, parsed, errs, '  (EMPTY or FORMAT MISMATCH: no conclusion)' if not parsed else ''))
print('NT proton', ' | '.join(hdr) or '-')
print('NT be-runtime-path mentions %d' % bert)
print('NT beclient-mentions all %d parsed %d unparsed %d' % (beall, beparsed, beall - beparsed))
for k, n in sorted(loaded.items()): print('NT loaddll %s x%d' % (k, n))
for k, n in sorted(kinds.items()): print('NT beclient %s x%d first %s' % (k, n, first[k]))
if not kinds and not loaded:   # 언급이 있는데 모두 미파싱이면 none이 아니라 무판정으로 표시한다(D17 이후)
    print('NT beclient none' if not beall else 'NT beclient UNPARSED-ONLY %d (no verdict)' % beall)
EOF
    ;;
*) sed -n '2,8p' "$0" ;;
esac
