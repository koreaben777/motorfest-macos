"""Build same-size replacements for a stopped, prepared TCM trial copy only."""
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
P16_FLAG = 'FEX_DYNAMICL1CACHEINCREASECOUNTHEURISTIC=125'


def padded(data, size):
    if len(data) > size or not data.endswith(b'\n'):
        raise ValueError('P7 trial slot too small or missing final newline')
    return data + b'\n' * (size-len(data))


def trial_loading(experiment, *, p23=False):
    data = (HERE / 'loading.py').read_bytes()
    if experiment not in ('p12', 'p13', 'p14', 'p16', 'p19'):
        return data
    # The sampler only uses game(), FEX and MiB. Reuse the existing helper slot.
    helper = data[:data.index(b'def buffers(')] + data[data.index(b'def game('):data.index(b'def stats(')]
    helper += (HERE / 'p12_guest.py').read_bytes()
    if experiment in ('p14', 'p16', 'p19'):
        helper += (HERE / 'p14_guest.py').read_bytes()
    if p23:
        helper += (HERE / 'p23_guest.py').read_bytes()
    return padded(helper, len(data))


def build(slice_ns=0, *, compare=False, experiment=None, profile=None, p23=False):
    # P16 reuses the exact P14 binary and probes. Only the L1 growth threshold changes.
    p19 = experiment == 'p19'
    if p23 and not p19:
        raise ValueError('P23 requires P19 sampler')
    p16 = experiment in ('p16', 'p19')
    if p16:
        experiment = 'p14'
    if experiment is not None and (experiment not in ('baseline', 'mtrack', 'disk', 'p11', 'p12', 'p13', 'p14') or compare or slice_ns):
        raise ValueError('choose one isolated FEX experiment')
    if (experiment in ('p13', 'p14')) != (profile is not None):
        raise ValueError('instrumentation requires its private FEX build')
    if slice_ns not in (0, 2000000):
        raise ValueError('unsupported P7 timeslice')
    play = (HERE / 'play.sh').read_bytes()
    stage = (HERE / 'stage.py').read_bytes()
    loading = trial_loading(experiment, p23=p23)
    sampler = (HERE / 'p6_guest.py').read_bytes()
    if experiment in ('mtrack', 'disk'):
        # Record only matches to the expected flags. Never log process environments.
        marker = b'    with open(target,'
        if sampler.count(marker) != 1:
            raise ValueError('unexpected sampler')
        check = b'''    try:
        env = (proc/'environ').read_bytes().split(b'\\0')
        flags = [b'FEX_SMCCHECKS=full', b'FEX_SMCCHECKS=mtrack', b'FEX_DISKCACHE=0', b'FEX_DISKCACHE=1']
        with target.with_suffix('.flags').open('x') as f:
            f.write(''.join(str(int(flag in env)) for flag in flags))
        del env
    except OSError:
        pass
'''
        sampler = sampler.replace(marker, check + marker)
    if experiment in ('p11', 'p12', 'p13', 'p14'):
        import base64
        import zlib
        marker = b"    with open(target, 'x', newline='') as file:"
        stamp = b'        stamp = now()'
        if sampler.count(marker) != 1 or sampler.count(stamp) != 1:
            raise ValueError('unexpected P9 sampler')
        if p16:
            check = f"""    if b'{P16_FLAG}' not in (proc/'environ').read_bytes().split(b'\\0'):
        raise SystemExit('P16 flag missing')
"""
            sampler = sampler.replace(marker, check.encode() + marker)
        sampler = sampler.replace(marker, b"""    if not p9:
        raise SystemExit('P11 requires --p9')
    from contextlib import closing
    with (open(target, 'x', newline='') as file,
          target.with_suffix('.p11').open('x', newline='') as side,
          closing(probe(proc, side)) as trace):
        next(trace)""")
        sampler = sampler.replace(stamp, stamp + b'\n        trace.send(stamp)')
        # Keep the existing trial slot size and hash the complete embedded source.
        source = (HERE / 'p11_guest.py').read_bytes() + sampler
        if experiment != 'p11':
            changes = [
                (b"          closing(probe(proc, side)) as trace):", b"""          target.with_suffix('.p12').open('x', newline='') as detail,
          closing(loading.details(proc, detail, lambda: time.clock_gettime_ns(time.CLOCK_BOOTTIME))) as more,
          closing(probe(proc, side)) as trace):
        next(more)"""),
                (b'        jit = {}', b"        data = b''\n        jit = {}"),
                (b'trace.send(stamp)', b'trace.send((stamp, data if jit else b""))'),
                (b'stamp = yield', b'stamp, stats = yield'),
                (b'values, state = main_snapshot(main)', b"""values, state = main_snapshot(main)
            more.send((stamp, state, stats))"""),
            ]
            if experiment == 'p14':
                changes.extend([
                    (b'          closing(probe(proc, side)) as trace):', b"""          target.with_suffix('.p14').open('x', newline='') as cache,
          closing(loading.replacements(cache)) as events,
          closing(probe(proc, side)) as trace):
        next(events)"""),
                    (b'more.send((stamp, state, stats))', b"""events.send((stamp, stats))
            more.send((stamp, state, b''))"""),
                ])
            if p19:
                # Keep the P11 wire format and older payload hashes. Neither ID contains PC bits.
                changes.extend([
                    (b'96, 1, 5000000, 5,', b'96, 1, 2000000, 5,'),
                    (b'yield when, kind, self.ids.setdefault(ip >> 6, len(self.ids)+1)', b"""group = self.ids.setdefault(ip >> 6, len(self.ids)+1)
            site = self.ids.setdefault((ip,), len(self.ids)+1) if kind == 'J' else 0
            yield when, kind, (group << 32) | site"""),
                ])
            if p23:
                # Reuse P11's native perf ring, keeping the earlier trial bytes intact.
                changes.extend([
                    (b'def __init__(self, proc):', b'def __init__(self, proc, switches=False):'),
                    (b"        struct.pack_into('=i', attr", b"""        if switches:
            # SW_DUMMY, TIME, sample_id_all, context_switch, user only, BOOTTIME.
            struct.pack_into('=IIQQQQQ', attr, 0, 1, 96, 9, 0, 4, 0, 96 | (1<<18) | (1<<25) | (1<<26))
        struct.pack_into('=i', attr"""),
                    (b'        self.tail = head', b"""        self.tail = head
        if proc is None:
            yield data
            return"""),
                    (b'          closing(probe(proc, side)) as trace):', b"""          target.with_suffix('.sched').open('xb') as switches_file,
          closing(loading.switches(proc, switches_file, Perf)) as sched,
          closing(probe(proc, side)) as trace):
        next(sched)"""),
                    (b'        trace.send((stamp, data if jit else b""))',
                     b'        trace.send((stamp, data if jit else b""))\n        sched.send(stamp)'),
                ])
            for old, new in changes:
                if source.count(old) != 1:
                    raise ValueError('unexpected P11 sampler')
                source = source.replace(old, new)
        payload = base64.b85encode(zlib.compress(source, 9))
        sampler = (b'import zlib, base64\nexec(compile(zlib.decompress(base64.b85decode('
                   + repr(payload).encode() + b")), __file__, 'exec'))\n")
    sampler = padded(sampler, len(stage))
    # Only the already-prepared trial has mf31 and mf32. Keep the manual exit path.
    script = play[:play.index(b'if [[ $#')] + play[play.index(b'[[ ${SteamAppId'):]
    marker = b'        exec "${args[@]}"\n'
    if script.count(marker) != 1:
        raise ValueError('unexpected launch path')
    hook = f'''probe="$HOME/mf31"
[[ -O $probe && ! -L $probe && ! -L $probe/stage.py && ! -L $probe/loading.py ]] || exit 1
(cd "$probe" && sha256sum -c - >/dev/null <<'HASH'
{sha256(sampler).hexdigest()}  stage.py
{sha256(loading).hexdigest()}  loading.py
HASH
) || exit 1
/usr/bin/python3 -IB "$probe/stage.py" --trial </dev/null >/dev/null 2>&1 &
export FEX_PROFILESTATS=1
'''
    if p16:
        hook += f'export {P16_FLAG}\n'
    if compare or experiment:
        if slice_ns:
            raise ValueError('comparison starts with the default slice')
        hook = hook.replace('--trial', '--p9')
    if profile is not None:
        base = (HERE.parent / 'install/profile').read_bytes()
        if len(profile) != len(base) or profile == base or profile[:20] != base[:20]:
            raise ValueError('unexpected trial executable')
        hook = f'''[[ $(sha256sum "$localdir/FEX-Emu/usr/bin/FEX" | cut -d' ' -f1) == {sha256(profile).hexdigest()} ]] || exit 1
''' + hook
    if compare:
        hook += '''runs=("$localdir"/p9-*.csv)
if [[ -f ${runs[0]} ]] && (( ${#runs[@]} % 2 )); then
'''
        slice_ns = 2000000
    if slice_ns:
        hook += f'''if [[ $(ps -o cls=,ni= -p $$) =~ ^[[:space:]]*TS[[:space:]]+0[[:space:]]*$ ]]; then
    chrt -o -T {slice_ns} -p 0 $$ || echo 'P7 timeslice unavailable' >&2
fi
'''
    if compare:
        hook += 'fi\n'
    if experiment == 'mtrack':
        if script.count(b'FEX_SMCCHECKS=full') != 1:
            raise ValueError('unexpected SMC configuration')
        script = script.replace(b'FEX_SMCCHECKS=full', b'FEX_SMCCHECKS=mtrack')
    if experiment == 'disk':
        # Identify the executable already verified against checked. Never open the default cache.
        config = b'''digest=$(sha256sum "$localdir/FEX-Emu/usr/bin/FEX" | cut -d' ' -f1)
        [[ $digest =~ ^[0-9a-f]{64}$ ]] || exit 1
        cache="$localdir/trial-$digest"
        [[ -d $cache ]] || mkdir -m700 "$cache"
        [[ -O $cache && ! -L $cache ]] || exit 1
        export PROTON_NO_NTSYNC=0 FEX_DISKCACHE=1 FEX_DISKCACHEPATH="$cache/"'''
        original = b'export PROTON_NO_NTSYNC=0 FEX_DISKCACHE=0 FEX_DISKCACHEPATH="$localdir/cache/"'
        if script.count(original) != 1:
            raise ValueError('unexpected disk cache configuration')
        script = script.replace(original, config)
    hook = '''for j in "${!args[@]}"; do
if [[ ${args[j]} == "$HOME/.local/share/Steam/compatibilitytools.d/fx_x64_fex/proton" &&
      ${args[j+1]:-} == waitforexitandrun && ( ${args[j+2]:-} == */TheCrewMotorfest.exe || ${args[j+2]:-} == */TheCrewMotorfest_BE.exe ) ]]; then
''' + hook + 'break\nfi\ndone\n'
    return padded(script.replace(marker, hook.encode()+marker), len(play)), sampler
