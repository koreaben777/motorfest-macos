"""Build same-size replacements for a stopped, prepared TCM trial copy only."""
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent


def padded(data, size):
    if len(data) > size or not data.endswith(b'\n'):
        raise ValueError('P7 trial slot too small or missing final newline')
    return data + b'\n' * (size-len(data))


def build(slice_ns=0, *, compare=False):
    if slice_ns not in (0, 2000000):
        raise ValueError('unsupported P7 timeslice')
    play = (HERE / 'play.sh').read_bytes()
    stage = (HERE / 'stage.py').read_bytes()
    loading = (HERE / 'loading.py').read_bytes()
    sampler = padded((HERE / 'p6_guest.py').read_bytes(), len(stage))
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
    if compare:
        if slice_ns:
            raise ValueError('comparison starts with the default slice')
        hook = hook.replace('--trial', '--p9')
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
    hook = '''for j in "${!args[@]}"; do
if [[ ${args[j]} == "$HOME/.local/share/Steam/compatibilitytools.d/fx_x64_fex/proton" &&
      ${args[j+1]:-} == waitforexitandrun && ( ${args[j+2]:-} == */TheCrewMotorfest.exe || ${args[j+2]:-} == */TheCrewMotorfest_BE.exe ) ]]; then
''' + hook + 'break\nfi\ndone\n'
    return padded(script.replace(marker, hook.encode()+marker), len(play)), sampler
