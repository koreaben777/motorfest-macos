"""SteamOS t25. Sample the largest Motorfest process, no raw logs or process memory."""
import collections
import ctypes
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
MiB = 1 << 20
FEX = Path.home()/'.local/share/Steam/steamapps/common/FEX-Emu/usr/bin/FEX'


def buffers(p):
    sizes = {}
    with (p/"smaps").open("rb") as f:
        for line in f:
            if b"FEXMemJIT" in line:
                size = int(next(f).split()[1])
                if size >= 16380:
                    for item in f:
                        if item.startswith(b"Rss:"):
                            sizes[hash(line)] = (size, int(item.split()[1]))
                            break
    old = getattr(buffers, "prev", set())
    buffers.prev = set(sizes)
    return [len(sizes), len(set(sizes)-old), max((s for s,r in sizes.values()),default=0), sum(r for s,r in sizes.values())]


def counters(data):
    # FEX-2612.1 FEXCore/Utils/SHMStats.h, v2 ARM64 Linux host, x86-64 guest.
    if len(data) < 64 or struct.unpack_from('<BBH', data) != (2, 1, 112):
        return {}
    out = {}
    for off in range(64, len(data) - 111, 112):
        _, tid, jit, signal, bus, smc, _, _, _, _, count, hit, miss, lookup, _ = struct.unpack_from('<II13Q', data, off)
        if tid:
            out[tid] = [jit, signal, bus, smc, count, hit, miss, lookup]
    return out


def game():
    found = []
    for p in Path('/proc').glob('[0-9]*'):
        try:
            if (p/'comm').read_text().lower().startswith('thecrewmotorf') and (p/'exe').samefile(FEX):
                found.append((int((p/'statm').read_text().split()[1]), p))
        except (OSError, ValueError, IndexError):
            continue
    return max(found, default=(0, None))[1]


def stats(p):
    for path in [p/'root/dev/shm'/('fex-'+p.name+'-stats'), Path('/dev/shm')/('fex-'+p.name+'-stats')]:
        try:
            with path.open('rb') as f:
                return counters(f.read(4*MiB))
        except OSError:
            pass
    return {}


def io(p):
    values = dict(x.split(': ') for x in (p/'io').read_text().splitlines())
    return [int(values[x]) for x in ('rchar','read_bytes','syscr','wchar')]


def sample(p):
    fex = stats(p)
    threads = {}
    for t in (p/'task').iterdir():
        try:
            name, rest = (t/'stat').read_text(errors='replace').rsplit(')', 1)
            state = rest.split()[0]
            wait = (t/'wchan').read_text().strip()
            running, queued, slices = map(int, (t/'schedstat').read_text().split())
            group = re.search('audio|sound|render|worker|vulkan|dxvk|fex|stream|network|wine|iojob|task|shader|load|profile|login|world|session', name.lower())
            role = 'main' if t.name == p.name else group[0] if group else 'other'
            block = next((k for k in ('futex','poll','sleep','wait','sock','io_','drm','pipe') if k in wait),state)
            threads[t.name] = [role,block,running,queued,slices,io(t)[0],fex.get(int(t.name))]
        except (OSError, IndexError, ValueError):
            continue
    proc = (p/'stat').read_text().rsplit(')',1)[1].split()
    return dict(buffers=buffers(p),t=int(time.time()),pid=p.name,start=proc[19],cpu=(int(proc[11])+int(proc[12]))/os.sysconf('SC_CLK_TCK'),
                rss=int(proc[21])*os.sysconf('SC_PAGESIZE')//MiB,io=io(p),threads=threads)


def watch_assets(documents=None):
    # Only count events in game data directories. Never read the asset contents.
    root = Path(os.environ.get('STEAM_COMPAT_INSTALL_PATH','/nonexistent'))
    if not root.is_dir():
        choices = list((Path.home()/'.local/share/Steam/steamapps/common').glob('*Motorfest*'))
        if len(choices)==1:
            root = choices[0]
    if not root.is_absolute() or 'motorfest' not in root.name.lower() or not root.is_dir():
        return -1, 0, {}
    libc = ctypes.CDLL(None)
    fd = libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
    if fd < 0:
        return -1, 0, {}
    n = 0
    for folder, dirs, files in os.walk(root):
        if n >= 500:
            break
        if files and libc.inotify_add_watch(fd,os.fsencode(folder),0x21) >= 0:
            n += 1
    local = {}
    if documents:
        for label, folder in [('docs',documents),('profile',documents/'ProfileCache')]:
            wd = libc.inotify_add_watch(fd,os.fsencode(folder),0x030001ab)
            if wd >= 0:
                local[wd] = label
    return fd, n, local


def archive(name):
    if name.startswith((b'prj_hawaii_',b'gfx_hawaii_landscape.')):
        return 'terrain' if name.startswith((b'prj_hawaii_terrain.',b'gfx_')) else 'region'
    return next((k for k in ('videos','cinematics','gui','gfx_vehicles','shadersobj','sounds','voices')
                 if name.startswith(k.encode())), 'other')


def events(fd, seen, local):
    opened = accessed = dropped = 0
    kinds = collections.Counter()
    if fd < 0:
        return None
    for _ in range(16):
        try:
            data = os.read(fd, 65536)
        except BlockingIOError:
            break
        off = 0
        while off < len(data):
            wd, mask, _, size = struct.unpack_from('iIII', data, off)
            off += 16
            if mask & 0x4000:
                dropped += 1
            if wd in local:
                # Skip directory enumeration (including the collector's own log scan).
                if mask & 0x40000000:
                    mask &= 0x8000
                for bit, action in [(1,'read'),(32,'open'),(0x18a,'write'),(0x8000,'lost')]:
                    if mask & bit:
                        kinds[local[wd]+'_'+action] += 1
            elif not mask & 0x40000000 and wd >= 0:
                name = data[off:off+size].split(b'\0',1)[0].lower()
                if mask & 1:
                    if name.endswith((b'.bfd',b'.b02')):
                        kinds[archive(name)] += 1
                    elif name.endswith(b'.toc'):
                        kinds['index'] += 1
                opened += bool(mask & 32)
                accessed += bool(mask & 1)
                seen.add((wd, hash(data[off:off+size])))
            off += size
    return [opened,accessed,len(seen),dropped,kinds]


def monitor(extra=None, documents=None):
    if os.environ.get('SteamAppId',os.environ.get('SteamGameId')) != '2698940':
        raise SystemExit('unexpected app')
    os.umask(0o077)
    parent = os.getppid()
    fd, n, local = watch_assets(documents)
    seen = set()
    hz = int(subprocess.check_output([HERE/'freq']))
    with (HERE/'samples').open('x') as out:
        print(json.dumps(dict(hz=hz,watches=n,local=list(local.values()))),file=out,flush=True)
        end = time.monotonic()+4200
        while os.getppid()==parent and time.monotonic()<end:
            p = game()
            try:
                row = sample(p) if p else dict(t=int(time.time()))
                row['assets'] = events(fd,seen,local)
                if extra:
                    row['stage'] = extra(p)
                print(json.dumps(row,separators=(',',':')),file=out,flush=True)
            except (OSError,ValueError,IndexError):
                pass
            time.sleep(3)


def report(start, length):
    with (HERE/'samples').open() as f:
        meta=json.loads(next(f))
        rows=[json.loads(line) for line in f if line.endswith('\n')]
    if start == 0:
        print('CLOCK',meta['hz'],'WATCH',meta['watches'])
        print('ROWS',len(rows),'MATCH',sum('pid' in x for x in rows))
        print('FEX',sum(any(t[6] for t in x.get('threads',{}).values()) for x in rows))
        starts={}
        for x in rows:
            if 'pid' in x:
                starts.setdefault(x['start'],[]).append(x)
        for series in sorted(starts.values(), key=len)[-5:]:
            print('RUN',time.strftime('%H%M%S',time.localtime(series[0]['t'])),len(series),max(x['rss'] for x in series))
        return
    if start < 240000:
        date=time.strftime('%Y%m%d',time.localtime(rows[0]['t']))
        start=int(time.mktime(time.strptime(date+str(start).zfill(6),'%Y%m%d%H%M%S')))
    rows=[x for x in rows if 'pid' in x and start<=x['t']<=start+length]
    if len(rows)<2 or len({x['start'] for x in rows})!=1:
        print('INCOMPLETE',len(rows))
        return
    a,b=rows[0],rows[-1]
    dt=b['t']-a['t']
    print('SPAN',dt,'SAMPLES',len(rows),'MAXGAP',max(y['t']-x['t'] for x,y in zip(rows,rows[1:])))
    print('CPU',round(b['cpu']-a['cpu']),'RSS',a['rss'],b['rss'])
    print('IO',*[round((v-u)/(1 if i==2 else MiB)) for i,(u,v) in enumerate(zip(a['io'],b['io']))])
    if a['assets']:
        print('ASSET',*[sum(x['assets'][i] for x in rows[1:]) for i in (0,1,3)],a['assets'][2],b['assets'][2])
    if all('buffers' in row for row in rows):
        maps = [row['buffers'] for row in rows]
        # The first sample can include mappings created before the selected window.
        print('JITMAP', sum(m[1] for m in maps[1:]), sum(m[1] > 0 for m in maps[1:]),
              max(m[2] for m in maps), sum(m[3] for m in maps) // len(maps))
    total=collections.Counter()
    waits=collections.defaultdict(collections.Counter)
    cost=collections.defaultdict(collections.Counter)
    for prev,row in zip(rows,rows[1:]):
        for tid,y in row['threads'].items():
            x=prev['threads'].get(tid)
            if not x or y[2]<x[2]:
                continue
            k='main' if tid==row['pid'] else tid
            waits[k][y[1]]+=1
            d=collections.Counter(cpu=(y[2]-x[2])/1e9,queue=(y[3]-x[3])/1e9,read=(y[5]-x[5])/MiB)
            if x[6] and y[6] and y[6][0]>=x[6][0]:
                d['observed']=d['cpu']
                for key,v,u in zip(('jit','signal','bus','smc','count','hit','miss','lookup'),y[6],x[6]):
                    d[key]=(v-u)/(meta['hz'] if key in ('jit','signal','lookup') else 1)
            cost[k].update(d)
            total.update(d)
    for keys in ('cpu observed jit signal lookup','count hit miss smc bus'):
        print('SUM',*[round(total[k]) for k in keys.split()])
    for k in sorted(cost,key=lambda k:(k=='main',cost[k]['cpu']),reverse=True)[:7]:
        role='main' if k=='main' else b['threads'].get(k,['gone'])[0]
        wait,num=waits[k].most_common(1)[0]
        print(role,wait,num,*[round(cost[k][v]) for v in ('cpu','queue','read','jit')])
    print('END',round(sum(x['queue'] for x in cost.values())))


if __name__ == '__main__':
    if sys.argv[1:]==['watch']:
        monitor()
    elif sys.argv[1:]==['check']:
        rd, wr = os.pipe()
        os.set_blocking(rd,False)
        os.write(wr,b''.join(struct.pack('iIII',1,m,0,0) for m in (0x40000021,32,32,8)))
        assert events(rd,set(),{1:'profile'})[4]=={'profile_open':2,'profile_write':1}
        os.close(rd)
        os.close(wr)
        assert archive(b'prj_hawaii_00_02.bfd')=='region' and archive(b'gfx_hawaii_landscape.b02')=='terrain'
        assert archive(b'gui.bfd')=='gui'
        header=struct.pack('<BBH60x',2,1,112)
        slot=struct.pack('<II13Q',0,3,*range(13))
        assert counters(header+slot)=={3:[0,1,2,3,8,9,10,11]}
        assert not counters(header+slot[:-1]) and not counters(bytes(176))
        print('PASS')
    else:
        report(*map(int,sys.argv[1:]))
