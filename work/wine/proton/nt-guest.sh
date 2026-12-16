#!/bin/bash
# SteamOS 데스크톱 Konsole에서 반입 디스크로부터 실행한다. 출력은 "NT " 줄만 쓰고, 계정·토큰·로그 원문은 출력하지 않는다.
#   check     도구·런타임 이름과 version, /tmp 종류, 이 게임 prefix 상태
#   prefix    이 게임 compatdata를 같은 폴더의 보존 이름으로 한 번 옮긴다(mv -n, 삭제·복사 없음)
#   logdir    /tmp(tmpfs)에 새 700 로그 폴더 /tmp/nthe-log를 만든다
#   toolinfo  공식 x86-64 Proton Experimental의 version·manifest·대상 파일 해시
#   install   공식 Experimental을 compatibilitytools.d/proton_exp_nthe로 복사하고 반입한 x86_64 파일만 바꾼다
#   summary F [RX]  로그 F에서 hard error·종료 숫자·제목(마스킹)을 요약한다. 본문은 출력하지 않고 허용 구절 RX의 일치 여부만 쓴다
set -uo pipefail
here=$(cd "$(dirname "$0")" && pwd -P)
S="$HOME/.local/share/Steam"; C="$S/steamapps/common"; P="$S/steamapps/compatdata/2698940"
L=/tmp/nthe-log; T="$S/compatibilitytools.d/proton_exp_nthe"
say() { printf 'NT %s\n' "$*"; }
x64_exp() {   # x86-64 Wine이 든 공식 Experimental 폴더
    local d
    for d in "$C"/*Experimental*; do
        [[ -f "$d/files/lib/wine/x86_64-unix/ntdll.so" && -f "$d/proton" ]] && { printf '%s\n' "$d"; return; }
    done
    return 1
}
case "${1:-}" in
check)
    say "tmp $(stat -f -c %T /tmp) groups $(id -Gn | wc -w)"
    for d in "$C"/*; do
        n=${d##*/}
        case $n in *Proton*|*SteamLinuxRuntime*|*FEX*)
            v=$(head -n1 "$d/version" 2>/dev/null | tr -cd '[:alnum:] ._-'); a=-
            [[ -d "$d/files/lib/wine/x86_64-unix" ]] && a=x86_64-unix
            [[ -d "$d/files/lib/wine/aarch64-unix" ]] && a="$a,aarch64-unix"
            say "tool [$(printf %s "$n" | tr -cd '[:alnum:] ()._-')] v[$v] $a" ;;
        esac
    done
    [[ -d "$S/compatibilitytools.d" ]] && say "compattools $(ls -A "$S/compatibilitytools.d" | tr -cd '[:alnum:]\n._-' | tr '\n' ' ')"
    for p in "$P" "$P".*; do [[ -e $p ]] && say "prefix ${p##*/} $(stat -c %F "$p") v[$(head -c 60 "$p/version" 2>/dev/null | tr -cd '[:alnum:] ._-')]"; done
    ;;
prefix)
    pgrep -f 'TheCrewMotorfest|upc\.exe|wineserver|steam\.exe' >/dev/null && { say "busy: game or wine running"; exit 1; }
    [[ -d $P && ! -L $P ]] || { say "no real prefix dir"; exit 1; }
    D="$P.nthe-preserved-arm64"
    [[ ! -e $D && ! -L $D ]] || { say "destination exists"; exit 1; }
    [[ $(stat -c %d "$P") == $(stat -c %d "${P%/*}") ]] || { say "different filesystem"; exit 1; }
    mv -n -T "$P" "$D" && [[ ! -e $P && -d $D ]] && say "prefix moved to ${D##*/} ($(du -sh "$D" | cut -f1))"
    ;;
logdir)
    [[ $(stat -f -c %T /tmp) == tmpfs ]] || { say "/tmp not tmpfs"; exit 1; }
    [[ ! -e $L && ! -L $L ]] || { say "$L exists"; exit 1; }
    mkdir -m 700 "$L" && say "logdir $L mode $(stat -c %a "$L") owner-ok $([[ $(stat -c %u "$L") == $(id -u) ]] && echo 1) fs $(stat -f -c %T "$L")"
    ;;
toolinfo)
    E=$(x64_exp) || { say "no x86-64 Experimental"; exit 1; }
    say "exp [${E##*/}] v[$(head -n1 "$E/version" | tr -cd '[:alnum:] ._-')]"
    say "manifest $(tr -s ' \t\n' ' ' < "$E/toolmanifest.vdf" | tr -cd '[:alnum:] "{}_./-' | head -c 300)"
    say "winever $(grep -a -o -m1 'wine-[0-9][0-9.]*[A-Za-z0-9.+_-]*' "$E/files/lib/wine/x86_64-unix/ntdll.so" | head -1)"
    for f in x86_64-unix/ntdll.so x86_64-unix/win32u.so x86_64-windows/user32.dll x86_64-windows/wow64win.dll x86_64-windows/ntdll.dll x86_64-windows/win32u.dll; do
        p="$E/files/lib/wine/$f"; say "file $f $(stat -c %s "$p") $(sha256sum "$p" | cut -c1-16)"
    done
    ;;
install)
    set -e
    E=$(x64_exp) || { say "no x86-64 Experimental"; exit 1; }
    [[ ! -e $T && ! -L $T ]] || { say "tool dir exists"; exit 1; }
    want="x86_64-unix/ntdll.so x86_64-unix/win32u.so x86_64-windows/user32.dll x86_64-windows/wow64win.dll"
    [[ $(awk '{print $2}' "$here/SHA256SUMS" | sed 's#^\./##' | tr '\n' ' ') == "$want " ]] || { say "payload list is not exactly: $want"; exit 1; }
    (cd "$here/files" && sha256sum -c --quiet ../SHA256SUMS) || { say "payload hash mismatch"; exit 1; }
    mkdir -p "$S/compatibilitytools.d"
    cp -a "$E" "$T" || { say "copy failed"; exit 1; }
    [[ -d $T && ! -L $T && $(stat -c %u "$T") == $(id -u) ]] || { say "new tool dir is not mine"; exit 1; }
    rt=$(realpath -e "$T")
    while read -r h f; do
        f=${f#./}; dst="$T/files/lib/wine/$f"; org="$E/files/lib/wine/$f"
        [[ $(realpath -e "${dst%/*}") == "$rt"/files/lib/wine/* ]] || { say "refusing $f: parent outside new tool dir"; exit 1; }
        [[ -f $dst && ! -L $dst && ! $dst -ef $org && ! -L $org && $(stat -c %u "$dst") == $(id -u) ]] || { say "refusing $f: not a separate regular file owned by me"; exit 1; }
        say "orig $f $(sha256sum "$org" | cut -c1-16)"
        m=$(stat -c %a "$dst"); chmod u+w "$dst"; ok=0; cp "$here/files/$f" "$dst" && ok=1; chmod "$m" "$dst"   # 실패해도 원래 모드로 되돌린다
        [[ $ok == 1 ]] || { say "copy $f failed"; exit 1; }
        [[ $(sha256sum "$dst" | cut -d' ' -f1) == "$h" ]] || { say "hash after copy differs: $f"; exit 1; }
        [[ $(sha256sum "$org" | cut -d' ' -f1) != "$h" ]] || { say "official file equals payload?: $f"; exit 1; }
        say "replaced $f ${h:0:16}"
    done < "$here/SHA256SUMS"
    v="$T/compatibilitytool.vdf"
    [[ ! -L $v && ( ! -e $v || -f $v ) ]] || { say "refusing: $v is a link or not a regular file"; exit 1; }
    cp "$here/compatibilitytool.vdf" "$v"
    say "installed ${T##*/} from [${E##*/}] v[$(head -n1 "$T/version" | tr -cd '[:alnum:] ._-')] size $(du -sh "$T" | cut -f1)"
    ;;
summary)
    python3 -I - "${2:?log}" ${3:+"$3"} <<'EOF'
import re, sys
from collections import defaultdict
lr = re.compile(r'^(\d+\.\d+):([0-9a-f]{4}):([0-9a-f]{4}):(\w+):(\w+):(\w+) ?(.*)$')
def dec(s):   # debugstr_wn: L"..." with \xxxx(4 hex), \n, \", \\ escapes
    m = re.search(r'L"(.*)"', s); s = m.group(1) if m else ''
    s = re.sub(r'\\([0-9a-f]{4})', lambda x: chr(int(x.group(1), 16)), s)
    return s.replace('\\n', ' / ').replace('\\r', '').replace('\\t', ' ').replace('\\"', '"').replace('\\\\', '\\')
SENS = [(r'[\w.+-]+@[\w-]+\.[\w.-]+', '<email>'), (r'[a-z][a-z0-9+.-]*://\S+', '<url>'), (r'\?[\w%.-]+=\S*', '<query>'),
        (r'\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b', '<guid>'),
        (r'[A-Za-z]:\\[^ "]*|/(?:home|tmp|run|usr|mnt|media)/[^ "]*', '<path>'), (r'\b[A-Za-z0-9+/=_-]{20,}\b', '<id>'), (r'\b\d{9,}\b', '<num>')]
def mask(s):
    n = 0
    for rx, rep in SENS:
        s, k = re.subn(rx, rep, s); n += k
    return s, n
ALLOW = re.compile(sys.argv[2]) if len(sys.argv) > 2 else None
if ALLOW and ALLOW.search(''): sys.exit('NT allow regex must not match an empty string')
total = parsed = 0
hdr, hard, term, events, mot, errs, prev = [], [], [], [], defaultdict(int), defaultdict(int), {}
cur = {}
for line in open(sys.argv[1], errors='replace'):
    total += 1
    line = line.rstrip('\n')
    if line.startswith('Proton: '): hdr.append(re.sub(r'[^A-Za-z0-9 ._-]', '', line[8:])[:60])
    m = lr.match(line)
    if not m: continue
    parsed += 1
    t, pid, tid, cls, ch, fn, rest = m.groups()
    if 'TheCrewMotorfest' in line: mot[pid] += 1
    if cls == 'err': errs[pid] += 1
    if fn == 'NtRaiseHardError' and cls == 'fixme':
        hard.append('%s pid %s tid %s %s | before %s' % (t, pid, tid, ' '.join(re.findall(r'0x[0-9a-f]+|\b\d+\b', rest)[:3]), prev.get(pid, '-')))
    elif ch == 'harderror':
        k = re.match(r'(text|caption)\[(\d+)\]', rest)
        if k and (pid, tid) in cur: cur[(pid, tid)][k.group(1)][int(k.group(2))] = dec(rest)
        elif not k:   # 메타 줄마다 새 이벤트
            ev = {'t': t, 'pid': pid, 'tid': tid, 'meta': ' '.join(re.findall(r'(?:style|timeout|text|caption) [0-9a-fx]+', rest)),
                  'text': {}, 'caption': {}}
            events.append(ev); cur[(pid, tid)] = ev
    elif ch == 'process' and fn == 'NtTerminateProcess':
        term.append('%s pid %s %s' % (t, pid, ' '.join(re.findall(r'(?:exit_code|self|process_exiting|code)[ =:]*-?[0-9a-fx]+|-?\b\d{3,}\b', rest))[:120]))
    prev[pid] = '%s:%s:%s' % (cls, ch, fn)
print('NT lines %d parsed %d%s' % (total, parsed, '  (EMPTY or FORMAT MISMATCH: no conclusion)' if not parsed else ''))
print('NT proton', ' | '.join(hdr) or '-')
for pid, n in sorted(mot.items()): print('NT pid %s motorfest-lines %d err %d' % (pid, n, errs[pid]))
for h in hard: print('NT hard', h)
print('NT harderror events %d' % len(events))
for i, ev in enumerate(events):
    print('NT ev%d %s pid %s tid %s %s' % (i, ev['t'], ev['pid'], ev['tid'], ev['meta']))
    txt, n = mask(''.join(ev['caption'][j] for j in sorted(ev['caption'])))
    print('NT ev%d caption%s [%s]' % (i, ' (masked %d)' % n if n else '', txt))
    body = ''.join(ev['text'][j] for j in sorted(ev['text']))   # 본문 원문은 출력하지 않는다
    a = ALLOW.search(body) if ALLOW else None
    print('NT ev%d text %d chars, allowed %s' % (i, len(body), repr(a.group(0)) if a else 'none'))
print('NT term events %d' % len(term))
for x in term[-12:]: print('NT term', x)
EOF
    ;;
*) sed -n '2,9p' "$0" ;;
esac
