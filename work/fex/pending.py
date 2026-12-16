"""Extend the private t26 build copy with per-thread pending-call snapshots."""
from pathlib import Path
p=Path('/d/t26/loading26.h')
text=p.read_text()
assert text.count('    record(line, n);')==2 and '/mf26/out/' in text
p.write_text('#include "/d/t26/pending.h"\n'+text.replace('/mf26/out/','/mf27/out/').replace('    record(line, n);',r'''    record(line, n);
    pending::sample(now, [](U sec, U tid, U nr, unsigned age, char type) {
      char msg[120];
      int len=snprintf(msg,sizeof msg,"P %lu %lu %lu %u %c\n",sec,tid,nr,age,type);
      record(msg,len);
    });''',1))
p=Path('Source/Tools/LinuxEmulation/LinuxSyscalls/Syscalls.cpp')
text=p.read_text()
at='  auto& Def = Definitions[SyscallNum];'
assert text.count(at)==1
end='#ifdef DEBUG_STRACE\n  Strace(Frame, Result);'
assert text.count(end)==1
text=text.replace(end,'  trace.finish(Result, mf26::record);\n'+end)
p.write_text('#include "/d/t26/loading26.h"\n'+text.replace(at,at+'\n  pending::Scope trace(Is64Bit && mf26::target, SyscallNum, GetArg(Is64Bit, Frame, 1), GetArg(Is64Bit, Frame, 2));'))
