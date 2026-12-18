// x86-64 Linux. Four indirect targets collide even at the maximum FEX L1 size.
// Distinct additions check the guest tag, including flags carried across the jump.
.global _start
.text
_start:
    lea one(%rip), %r8
    lea two(%rip), %r9
    lea three(%rip), %r10
    lea four(%rip), %r11
    mov $8000000, %ecx
    xor %eax, %eax
    test %ecx, %ecx
    jmp *%r8
fail:
    mov $1, %edi
    jmp done
finish:
    cmp $120000000, %eax
    jne fail
    xor %edi, %edi
done:
    mov $60, %eax
    syscall

.p2align 20
one:
    jz finish
    add $1, %eax
    jmp *%r9
.p2align 20
two:
    add $2, %eax
    jmp *%r10
.p2align 20
three:
    add $4, %eax
    jmp *%r11
.p2align 20
four:
    add $8, %eax
    dec %ecx
    jmp *%r8
