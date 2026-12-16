// FEX full SMC, x86-64 Linux. Each pass must keep both long jumps and calls correct.
.global _start
.text
_start:
    mov $6, %r12d
    // Enter the same translation block every time, even with multiblock enabled.
    lea pass(%rip), %r13
    jmp *%r13
helper:
    add $7, %rax
    ret
pass:
    xor %eax, %eax
    call helper
    // 1,200,000 instances of add $1, %eax.
    .fill 1200000, 3, 0x01c083
    call helper
    cmp $1200014, %eax
    jne fail
    mov $1, %eax
    mov $1, %edi
    lea ok(%rip), %rsi
    mov $3, %edx
    syscall
    dec %r12d
    je finish
    jmp *%r13
finish:
    xor %edi, %edi
    jmp done
fail:
    mov $1, %edi
done:
    mov $60, %eax
    syscall
ok: .ascii "OK\n"
