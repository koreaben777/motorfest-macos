// x86-64 Linux. Report three CLOCK_MONOTONIC timespecs around one cold pass
// and 500 more passes through exactly the same indirect entry point.
.global _start
.text
_start:
    sub $48, %rsp
    mov %rsp, %rsi
    lea again(%rip), %r8
    mov $1, %ebx
stamp:
    mov $1, %edi
    mov $228, %eax
    syscall
    test %eax, %eax
    jne fail
    add $16, %rsi
    test %ebx, %ebx
    jz finish
    jmp *%r8
again:
    xor %eax, %eax
    .rept 100000
    test $1, %eax
    jnz 1f
    inc %eax
1:
    inc %eax
    .endr
    cmp $200000, %eax
    jne fail
    dec %ebx
    jz complete
    jmp *%r8
complete:
    lea 16(%rsp), %rax
    cmp %rax, %rsi
    jne stamp
    mov $500, %ebx
    jmp stamp
finish:
    mov $1, %edi
    mov $1, %eax
    mov %rsp, %rsi
    mov $48, %edx
    syscall
    cmp $48, %eax
    jne fail
    xor %edi, %edi
    jmp done
fail:
    mov $1, %edi
done:
    mov $60, %eax
    syscall
