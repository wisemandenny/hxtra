@ Global Input Sidechain: K25 Per Blk, K26 Force In. The DSP wrapper must
@ consume these before USB monitoring, Phones, DI Blend and stock control.
@ No block parameter is written. Every code is immediately followed by a valid
@ USB In 1/2 Trim, so the app does not retain this module's carrier.
.syntax unified
.thumb
.include "hxtra.inc"
.include "gate_global.inc"
.ifdef TRIM_RECORD
.include "trim_guard.inc"
.endif
.equ TRIM_NAME, 4209
.equ TRIM_ID, 0x99
.equ FLOAT, 3

.thumb_func
gate_dest_after:                    @ chain handler (ctx, app, path, value)
    cmp r4, #0                     @ chain_cave preserves the stock result in r4 for after handlers
    blt 1f                         @ stock rejected the send: the app may not be readable
    cmp r2, #0
    it ne
    bxne lr
    b gate_send
1:  bx lr

.thumb_func
gate_send:                          @ (ctx, app): boot/reload, also called by USB monitoring
    cmp r0, #0
    it ne
    cmpne r1, #0
    it eq
    bxeq lr
    adr r12, gate_ctx
    strd r0, r1, [r12]
    push {r4-r8, lr}
    sub sp, #24                     @ code record, handle, trim record, first send result
    ldr r4, [r0, #0xc]
    adds r4, #4
    ldr.w r5, [r1, #0xac8]
    mov r0, r4
    mov r1, r5
    movw r2, #TRIM_NAME
    add r3, sp, #8
    ldr r6, =PARAM_FIND
    blx r6
    cmp r0, #0
    blt gate_send_done
    movs r0, #TRIM_ID
    add r1, sp, #12
    ldr r6, =GET_VALUE
    blx r6
    cmp r0, #0
    blt gate_send_done
    ldrb r0, [sp, #12]
    cmp r0, #FLOAT
    bne gate_send_done
    vldr s0, [sp, #16]
    ldr r0, =0xc2700000             @ -60 dB
    vmov s1, r0
    vcmp.f32 s0, s1
    vmrs APSR_nzcv, fpscr
    blt gate_send_done
    bvs gate_send_done              @ invalid stored data: never change the audio gain
    vmov.f32 s1, #18.0
    vcmp.f32 s0, s1
    vmrs APSR_nzcv, fpscr
    bgt gate_send_done
gate_trim_ready:
    movs r0, #FLOAT
    str r0, [sp, #12]
    str r0, [sp]
    bl gate_setting
    mov r7, r0
    adds r0, #25
    movw r1, #1000
    muls r0, r1, r0
    vmov s0, r0
    vcvt.f32.s32 s0, s0
    vldr s1, [sp, #16]
    vadd.f32 s0, s0, s1
    vstr s0, [sp, #4]
    mov r0, r4
    mov r1, r5
    ldr r2, [sp, #8]
    mov r3, sp
    ldr r6, =PARAM_SEND
    blx r6
    str r0, [sp, #20]
    mov r0, r4
    mov r1, r5
    ldr r2, [sp, #8]
    add r3, sp, #12                 @ restore even when the carrier send failed
    blx r6
    cmp r0, #0
    blt gate_send_done
    ldr r0, [sp, #20]
    cmp r0, #0
    blt gate_send_done
    adr r0, gate_seen
    strb r7, [r0]
gate_send_done:
    add sp, #24
    pop {r4-r8, pc}

.thumb_func
gate_changed:
    cmp r1, #SETTING_GATE_SIDECHAIN_GLOBAL
    it ne
    bxne lr
    b gate_page

.thumb_func
gate_page:                         @ changed value, click/reset or HX Edit globals
    push {r3, lr}
    bl gate_setting
    adr r1, gate_seen
    ldrb r1, [r1]
    cmp r0, r1
    pop {r3, lr}
    it eq
    bxeq lr
    adr r12, gate_ctx
    ldrd r0, r1, [r12]
    b gate_send

gate_setting:
    movs r0, #SETTING_GATE_SIDECHAIN_GLOBAL
    movs r1, #SETTING_GATE_SIDECHAIN_GLOBAL_MAX
    movs r2, #SETTING_GATE_SIDECHAIN_GLOBAL_DEFAULT
    b hxtra_setting_get

.ifdef TRIM_RECORD
TRIM_INIT_GUARD gate_io_save, gate_io_read, gate_io_saved
.endif
HXTRA_SETTING_GET
.ltorg
.p2align 2
gate_ctx:
    .word 0, 0
gate_seen:
    .byte 0xff
