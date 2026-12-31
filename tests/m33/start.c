/* SPDX-License-Identifier: AGPL-3.0-or-later */
#include <stdint.h>
#include <stdlib.h>
extern uint32_t bss_start, bss_end, stack_top;
extern void initialise_monitor_handles(void);
int main(void);
void reset(void) {
    for (uint32_t *p = &bss_start; p < &bss_end; p++) *p = 0;
    initialise_monitor_handles();
    exit(main());
}
static void fault(void) { exit(3); }
__attribute__((section(".vectors"), used)) static void *const vectors[8] = {
    &stack_top, (void *)reset, (void *)fault, (void *)fault, (void *)fault, (void *)fault, (void *)fault, (void *)fault };
