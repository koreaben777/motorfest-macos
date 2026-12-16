#include <CodeEmitter/Emitter.h>
#include <cassert>
#include <cstdio>

using namespace ARMEmitter;

struct Test : Emitter {
  using Emitter::Emitter;

  void run(uint8_t size, bool trial) {
    // FEX Linux ARM64 temporaries and one of the x64 guest registers.
    XRegister TMP1{0}, TMP2{1}, TMP3{2}, Base{4};
    struct { uint8_t CodeLength; } info{size};
    auto Op = &info;
    int len = Op->CodeLength;
    if (trial) {
#include "trial.inc"
    } else {
#include "base.inc"
    }
    assert(len == 0);
  }

  void difference() {
    XRegister Dst{0}, TMP1{0}, CRC32Reg{3};
#include "difference.inc"
  }
};

int main() {
  puts(".text");
  for (int n = 1; n <= 64; ++n) {
    size_t before = 0;
    for (bool trial : {false, true}) {
      uint32_t buf[128]{};
      Test emitter(reinterpret_cast<uint8_t*>(buf), sizeof buf);
      emitter.run(n, trial);
      size_t count = emitter.GetCursorOffset() / 4;
      if (trial) assert(count + 1 == before);
      else before = count;
      const char *prefix = trial ? "new" : "old";
      printf(".p2align 6\n.globl _%s%d\n_%s%d:\nmov x4,x0\n", prefix, n, prefix, n);
      for (size_t i = 0; i < count; ++i) printf(".long 0x%08x\n", buf[i]);
      puts("ret");
      if (trial) {
        emitter.difference();
        assert(emitter.GetCursorOffset() == (count + 1) * 4);
        printf(".globl _diff%d\n_diff%d:\nmov w3,w1\nmov x4,x0\n", n, n);
        for (size_t i = 0; i <= count; ++i) printf(".long 0x%08x\n", buf[i]);
        puts("ret");
      }
    }
  }
}
