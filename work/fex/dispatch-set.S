// x86-64 Linux. Visit each 16-byte-aligned function once per pass in a fixed permutation.
// Each target adds its unique number. Verify the sum across all passes modulo 2^32.
#ifndef COUNT
#define COUNT 4096
#endif
#ifndef VISITS
#define VISITS 8388608
#endif
.if (COUNT & (COUNT-1)) || (VISITS % COUNT)
.error "COUNT must be a power of two and divide VISITS"
.endif
.global _start
.text
_start:
    lea targets(%rip), %r8
    mov $VISITS, %ecx
    xor %eax, %eax
    xor %edx, %edx
next:
    add $4051, %edx
    and $(COUNT-1), %edx
    mov %edx, %esi
    shl $4, %esi
    add %r8, %rsi
    jmp *%rsi
back:
    dec %ecx
    jne next
    cmp $((VISITS/2 * (COUNT-1)) & 0xffffffff), %eax
    setne %dil
    movzbl %dil, %edi
    mov $60, %eax
    syscall
.p2align 14
targets:
    .set number, 0
    .rept COUNT
    add $number, %eax
    jmp back
    .p2align 4
    .set number, number+1
    .endr
