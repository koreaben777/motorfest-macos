"""Apply once in a private copy of the Linux FEX-2612.1 sources for t26."""
from pathlib import Path

core = Path('FEXCore/Source/Interface/Core')
passthrough = Path('Source/Tools/LinuxEmulation/LinuxSyscalls/Syscalls/Passthrough.cpp')

def instrument(path, changes):
    body = path.read_text()
    for old, new in changes:
        if body.count(old) != 1:
            raise SystemExit(f'unexpected source in {path}: {old}')
        body = body.replace(old, new)
    path.write_text('#include "/d/t26/loading26.h"\n' + body)

instrument(core/'Core.cpp', [
    ('  if (Config.GlobalJITNaming()) {\n    Symbols.RegisterJITSpace', '  ++mf26::totals[mf26::alloc];\n  if (Config.GlobalJITNaming()) {\n    Symbols.RegisterJITSpace'),
    ('  if (NewCodeBuffer) {', '  ++mf26::totals[NewCodeBuffer ? mf26::reset : mf26::flush];\n  if (NewCodeBuffer) {'),
    ('  // The core managed to compile the code.', '  mf26::block(GuestRIP, Region ? Region->FileInfo.Filename.c_str() : nullptr);')
])
instrument(core/'JIT/JIT.cpp', [('      CTX->ClearCodeCache(ThreadState);','      ++mf26::totals[mf26::full];\n      CTX->ClearCodeCache(ThreadState);')])
changes = []
for name,argc in [('futex',6),('futex_waitv',5),('ioctl',3),('sendto',6),('recvfrom',6),('sendmsg',3),('recvmsg',3)]:
    original = f'SyscallPassthrough{argc}<SYSCALL_DEF({name})>'
    args = 'abcdef'[:argc]
    params = ', '.join('uint64_t '+a for a in args)
    call = f'{original}(frame, {", ".join(args)})'
    if name == 'futex':
        body = f"""
    if (!mf26::target) return {call};
    auto op = b & 127;
    if ((op == 0 || op == 9) && gettid() == getpid()) {{
      mf26::Wait w(a);
      return w.done({call});
    }}
    bool candidate = (op == 1 || op == 10) && mf26::waiting == a;
    auto r = {call};
    if (candidate && int64_t(r)>0 && mf26::waiting == a) mf26::peer = gettid();
    return r;"""
    elif name == 'futex_waitv':
        body = f"""
    if (!mf26::target || gettid() != getpid()) return {call};
    mf26::Wait w(0);
    return w.done({call});"""
    elif name == 'ioctl':
        body = f"""
    if (!mf26::target) return {call};
    auto t = mf26::us(CLOCK_MONOTONIC);
    auto r = {call};
    if (int64_t(r)>=0) ++mf26::totals[mf26::ioctlok];
    mf26::totals[mf26::ioctlus] += mf26::us(CLOCK_MONOTONIC)-t;
    return r;"""
    else:
        k = name[:4]
        body = f"""
    auto r = {call};
    if (mf26::target && int64_t(r)>0) {{
      ++mf26::totals[mf26::{k}ok];
      mf26::totals[mf26::{k}bytes] += r;
    }}
    return r;"""
    changes.append((f'{name}, {original}', f'{name}, [](FEXCore::Core::CpuStateFrame* frame, {params}) -> uint64_t {{{body}\n  }}'))
instrument(passthrough, changes)
