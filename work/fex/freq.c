#include <stdio.h>

int main(void) {
    unsigned long hz;
    __asm__ volatile("mrs %0, cntfrq_el0" : "=r"(hz));
    printf("%lu\n", hz);
}
