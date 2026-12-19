"""Add an explicit layer only to an offline P19 trial. Never edit the play image."""
from hashlib import sha256
from p7_stage import build, padded, trial_loading

# Unused P26 helper slots in the disposable clone.
SLOTS = {'freq': 'd7af997068c87dbac9a638e1e8683b602fac3d202f19e542990c2a6017813003',
         'trial26.sh': 'ffb61fadd1f60eb4624a1859329ca0cc1a270cdee2a4c3401397cf4ca755e02f'}


def runtime_wrapper(*, enable_layer=True):
    # Set loader variables inside the Steam runtime, then hand control to Proton.
    patch = b"""import os, sys
from pathlib import Path

env = os.environ
d = env.pop('TCM_P22_DIR')
if Path(d).parent != Path.home()/'mf32' or not Path(d, 'p22.json').is_file():
    raise SystemExit(1)
for k, v in [('VK_LAYER_PATH', d), ('VK_INSTANCE_LAYERS', 'VK_LAYER_TCM_p22')]:
    env[k] = v + (':' + env[k] if env.get(k) else '')
os.execv(sys.argv[1], sys.argv[1:])
"""
    if not enable_layer:
        # P22d keeps the same manifest, loader search path and P19 sampler.
        activation = b", ('VK_INSTANCE_LAYERS', 'VK_LAYER_TCM_p22')"
        if patch.count(activation) != 1:
            raise ValueError('unexpected P22 activation')
        patch = patch.replace(activation, b'')
    return patch


CONTROL = 'b865a5a842ab7d5ca076b78c8f6e5776f0048017cfbd197fd0ce2783e85d197c'
P23 = {
    'control': CONTROL,
    'branches': '23ad99a811361e893cf291cd584ded1492c60215ca690361c5198d99aeea35a9',
    'lookup': '1bf16cc55b1059a0c1a5fb7f42ec1aaf421b71003b16884f894097f2cc9a3ece',
    'both': '23ac2eed3c4cee66f7d9af2ec2da81a4486164c489c2f9bfcceea2d0ea6d5fb0',
}


def prepare(profile, library, *, enable_layer=True, variant=None):
    p23 = variant is not None
    if sha256(profile).hexdigest() != (P23.get(variant) if p23 else CONTROL):
        raise ValueError('unexpected FEX trial build')
    if p23 and (not enable_layer or sha256(library).hexdigest() !=
                '451a130ac3a51a3d68b5865225e103d2e11532ff3ef20e4b70423a1e597594a2'):
        raise ValueError('P23 layer required')
    if (not library.startswith(b'\x7fELF\x02\x01') or library[16:20] != b'\x03\x00>\x00'
            or len(library) > 70496):
        raise ValueError('expected Linux x86-64 layer')
    play, sampler = build(experiment='p19', profile=profile, p23=p23)
    layer = library.ljust(70496, b'\0')
    setup = padded(b'''dir=$(mktemp -d "$localdir/p22.XXXXXXXX") || exit 1
cat > "$dir/p22.json" <<EOF
{"file_format_version":"1.1.2","layer":{"name":"VK_LAYER_TCM_p22","type":"GLOBAL",
 "library_path":"$probe/freq","api_version":"1.3.0","implementation_version":"1",
 "description":"TCM P22","library_arch":"64"}}
EOF
cat > "$dir/launch.py" <<'PYTHON'
''' + runtime_wrapper(enable_layer=enable_layer) + b'''PYTHON
export TCM_P22_DIR="$dir"
args=("${args[@]:0:j}" /usr/bin/python3 -IB "$dir/launch.py" "${args[@]:j}")
''', 1799)
    marker = b'HASH\n) || exit 1\n'
    if play.count(marker) != 1:
        raise ValueError('unexpected P19 layout')
    hashes = (sha256(layer).hexdigest() + '  freq\n' + sha256(setup).hexdigest() + '  trial26.sh\n').encode()
    hook = b'[[ ! -L $probe/freq && ! -L $probe/trial26.sh ]] || exit 1\nsource "$probe/trial26.sh"\n'
    script = play.rstrip() + b'\n'
    script = script.replace(marker, hashes + marker + hook)
    extra = {'loading.py': trial_loading('p19', p23=True)} if p23 else {}
    return {**extra, 'play.sh': padded(script, len(play)), 'stage.py': sampler, 'freq': layer, 'trial26.sh': setup}
