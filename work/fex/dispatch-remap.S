// x86-64 Linux. Alternate two colliding targets, change one page, then re-enter it.
.global _start
.text
_start:
    lea first(%rip), %r8
    lea second(%rip), %r9
    mov $1, %r12d
run:
    mov $20, %ecx
    xor %eax, %eax
    jmp *%r8
check:
    imul $20, %r12d, %edx
    cmp %edx, %eax
    jne fail
    cmp $100, %r12d
    je ok
    mov %r8, %rdi
    mov $16384, %esi
    mov $3, %edx
    mov $10, %eax
    syscall
    test %eax, %eax
    jne fail
    inc %r12d
    mov %r12b, 2(%r8)
    mov $5, %edx
    mov $10, %eax
    syscall
    test %eax, %eax
    jne fail
    jmp run
fail:
    mov $1, %edi
    jmp done
ok:
    xor %edi, %edi
done:
    mov $60, %eax
    syscall
.p2align 20
first:
    .byte 0x83, 0xc0, 0x01  // add $1, %eax
    jmp *%r9
.p2align 20
second:
    dec %ecx
    jz check
    jmp *%r8
