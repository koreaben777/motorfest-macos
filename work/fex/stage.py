"""SteamOS, App 2698940. Print fixed categories and counts only."""
import collections
import json
import os
from pathlib import Path
import re
import sys
import time

HERE = Path(__file__).resolve().parent
drive = Path.home()/'.local/share/Steam/steamapps/compatdata/2698940-fx-x64/pfx/drive_c'
launcher = drive/'Program Files (x86)/Ubisoft/Ubisoft Game Launcher/logs'
documents = drive/'users/steamuser/Documents/TheCrewMotorfest'
patterns = [re.compile(p,re.I) for p in (b'login|authentication',b'success|connected',b'error|failed|timeout',b'world|streaming|loading')]
positions = {}
status403 = re.compile(rb'\bstatus\s*(?:code)?\s*[:=]?\s*403\b',re.I)

def refusals(data):
    return [len(status403.findall(data)), sum(b'MercuryTokenGet' in line and b'40307' in line for line in data.splitlines())]

def logs():
    count = [0]*9
    for base,pattern in ((launcher,'*_log.txt'), (launcher,'*.log'), (documents,'*.log')):
        for f in base.glob(pattern):
            try:
                if f.is_symlink() or not f.is_file():
                    continue
                size = f.stat().st_size
                prev = positions.get(f, size)
                positions[f] = size
                count[0] += 1
                if prev == size:
                    continue
                with f.open('rb') as stream:
                    start = max(prev if prev<size else 0, size-262144)
                    stream.seek(start)
                    data = stream.read(size-start)
                count[1] += len(data)
                count[2] += int(size-start==262144)
                for i,regex in enumerate(patterns,3):
                    count[i] += len(regex.findall(data))
                for i,n in enumerate(refusals(data),7):
                    count[i] += n
            except OSError:
                count[2] += 1
    return count

def stage(p):
    result = dict(log=logs())
    if not p:
        return result
    try:
        own = set()
        nt = 0
        for entry in (p/'fd').iterdir():
            try:
                link = os.readlink(entry)
                nt += link == '/dev/ntsync'
                if link.startswith('socket:['):
                    own.add(link[8:-1])
            except FileNotFoundError:
                pass
        result['nt'] = nt
        tcp = syn = udp = tx = rx = close_wait = 0
        for proto in ('tcp','tcp6','udp','udp6'):
            for line in (p/'net'/proto).read_text().splitlines()[1:]:
                x = line.split()
                if x[9] not in own:
                    continue
                if proto.startswith('udp'):
                    udp += 1
                else:
                    tcp += x[3]=='01'
                    syn += x[3]=='02'
                    close_wait += x[3]=='08'
                    sent, received = (int(v,16) for v in x[4].split(':'))
                    tx += sent
                    rx += received
        result['net'] = [tcp,syn,udp,tx+rx]
        result['queues'] = [tx,rx,close_wait]
    except (OSError,ValueError,IndexError):
        pass
    return result

def moments():
    with (HERE/'samples').open() as f:
        next(f)
        return [json.loads(x) for x in f if x.endswith('\n')]

def report(hms, length, pending=False):
    rows = moments()
    date = time.strftime('%Y%m%d',time.localtime(rows[0]['t']))
    t = int(time.mktime(time.strptime(date+hms,'%Y%m%d%H%M%S')))
    rows = [r for r in rows if t<=r['t']<=t+length and 'pid' in r]
    if len(rows)<2 or len({(r['pid'],r['start']) for r in rows})!=1:
        print('INCOMPLETE',len(rows))
        return
    networks = [r['stage']['net'] for r in rows if 'net' in r['stage']]
    print('SPAN',len(rows),rows[-1]['t']-rows[0]['t'])
    if networks:
        print('NET',len(networks),*[max(x) for x in zip(*networks)],sum(a[0]>0 for a in networks))
    nt = [r['stage']['nt'] for r in rows if 'nt' in r['stage']]
    if nt:
        print('NTSYNC',len(nt),sum(n>0 for n in nt))
    lg = [r['stage']['log'] for r in rows[1:]]
    print('LOG',max(x[0] for x in lg),*[sum(x) for x in list(zip(*lg))[1:]])
    path = HERE/'out'/rows[0]['pid']
    if not path.is_file():
        print('NO TRACE')
        return
    cs,ws = [],[]
    blocked = {}
    with path.open() as f:
        for line in f:
            if not line.endswith('\n'):
                continue
            kind,*items = line.split()
            if kind=='P':
                sec,tid,nr,ms,device=items
                if t<=int(sec)<=t+length:
                    key=(tid,nr,device)
                    blocked[key]=max(blocked.get(key,0),int(ms))
                continue
            a = list(map(int,items))
            if kind=='C' and t<=a[0]<=t+length:
                cs.append(a)
            if kind=='W' and t*1000000<=a[0]<(t+length)*1000000:
                ws.append(a)
    roles = {k:v[0] for r in rows for k,v in r['threads'].items()}
    if pending:
        groups = collections.defaultdict(list)
        for (tid,nr,device),age in blocked.items():
            groups[roles.get(tid,'unknown'),nr,device].append(age)
        for key,ages in sorted(groups.items(),key=lambda x:-max(x[1])):
            print('WAIT',*key,len(ages),max(ages)//1000)
        print('DONE')
        return
    if len(cs)>1:
        d = [b-a for a,b in zip(cs[0],cs[-1])]
        print('SEC',len(cs),d[0],max(b[0]-a[0] for a,b in zip(cs,cs[1:])))
        print('CODE',*d[1:4])
        print('CACHE',*d[4:8])
        print('EXE',*d[8:10])
        print('MSG',*d[10:14])
        print('IOCTL',d[14],d[15]//1000)
        print('SYNC',d[16],d[17]//1000,*d[18:])
    if ws:
        print('LONG',len(ws),sum(a[1] for a in ws)//1000,max(a[1] for a in ws)//1000)
        print('RET',sum(a[3]>=0 for a in ws),sum(a[3]==-110 for a in ws),sum(a[4]>0 for a in ws))
        bykey = collections.Counter()
        for _,dt,key,rc,tid in ws:
            bykey[key] += dt
        for key,dt in bykey.most_common(3):
            group = [a for a in ws if a[2]==key]
            peers = collections.Counter(a[4] for a in group if a[4])
            tid,n = peers.most_common(1)[0] if peers else (0,0)
            print('OBJ',key,len(group),dt//1000,max(a[1] for a in group)//1000,roles.get(str(tid),'unknown'),n)
    print('DONE')

if __name__=='__main__':
    if sys.argv[1]=='watch':
        sys.path.insert(0,str(HERE))
        import loading
        loading.monitor(stage,documents)
    elif sys.argv[1]=='check':
        assert len(logs())==9
        assert refusals(b'MercuryTokenGet.cpp http status: 403 errorCode: 40307\nstatus: 40307')==[1,1]
        if sys.platform=='linux':
            assert len(stage(Path('/proc/self'))['net'])==4
        print('CHECK PASS')
    else:
        report(sys.argv[1],int(sys.argv[2]),sys.argv[3:]==['pending'])
