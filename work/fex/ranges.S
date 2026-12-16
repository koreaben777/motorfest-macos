// x86-64 Linux. Translate branches on both sides of a VMA split, then merge it.
.global _start
.text
_start:
    mov $7, %edx
again:
    lea boundary(%rip), %rdi
    mov $16384, %esi
    mov $10, %eax  // mprotect, first RWX then RX
    syscall
    test %eax, %eax
    jne fail
    call branches
    cmp $257, %eax
    jne fail
    sub $2, %edx
    cmp $5, %edx
    je again
    xor %edi, %edi
    jmp done
fail:
    mov $1, %edi
done:
    mov $60, %eax
    syscall

.p2align 14
.macro group
    .rept 128
    inc %eax
    jz fail
    .endr
.endm
    // The last inc and the next group share a block across the page boundary.
    .space 16384 - 128 * 8 - 2
branches:
    group
    inc %eax
boundary:
    group
    ret
    .p2align 14
