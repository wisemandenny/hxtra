@ These chain handlers run inside stock I/O init's existing store mutex.
@ r3 is the original PGET destination; chain_cave preserves the stock result.
.macro TRIM_INIT_GUARD save, read, saved
.thumb_func
\save:
    ldr r0, =TRIM_RECORD
    ldr r2, [r0, #4]
    ldr r3, [r0, #8]
    adr r1, \saved
    stm r1, {r2, r3}
    bx lr

.thumb_func
\read:
    ldr r0, =TRIM_RECORD + 4
    cmp r3, r0
    bne 1f
    ldrb r0, [r3]
    cmp r0, #3
    bne 1f
    vldr s0, [r3, #4]
    movw r0, #500
    vmov s1, r0
    vcvt.f32.s32 s1, s1
    vcmp.f32 s0, s1
    vmrs APSR_nzcv, fpscr
    bvs 1f
    ble 1f
    adr r0, \saved
    ldm r0, {r1, r2}
    str r1, [r3]
    str r2, [r3, #4]
1:  bx lr

.p2align 2
\saved:
    .space 8
.endm
