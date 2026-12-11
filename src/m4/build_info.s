@ build_info.s - HX Edit's editor service gets command CMD (tools/usb_commands.py): what this build has. Its reply's result is the
@ map tools/features/build_info.py packs when it builds the firmware, {0: version, 1: [features], 2: NAM A2 Lite's slots,
@ 3: {setting: value}}, with each setting's value read now, through HXTRA_SETTING_GET, into its uint32. The request's params
@ are not read. tools/features/build_info.py chains build_info_register after the editor's registrations at boot.
.syntax unified
.thumb
.include "hxtra.inc"
.include "usb.inc"                  @ CMD: this feature's line in tools/usb_commands.py
.equ USB_REGISTER, 0x28e165f1       @ (command, &{first, then, 0}): the editor service's command table
.equ USB_NO_PARAMS, 0x28e19205      @ () -> 0: the commands' second step, unused
.equ USB_REPLY, 0x28e15b31          @ (stream, seq, status, result, [sp] its bytes): a whole reply

build_info_register:                @ after the editor registers its commands at boot: CMD too
    push {r4, lr}
    sub sp, #16
    adr.w r0, build_info_cmd
    orr r0, r0, #1
    ldr r1, =USB_NO_PARAMS
    movs r2, #0
    str r0, [sp, #4]
    str r1, [sp, #8]
    str r2, [sp, #12]
    movs r0, #CMD
    add r1, sp, #4
    ldr r3, =USB_REGISTER
    blx r3
    add sp, #16
    pop {r4, pc}

build_info_cmd:                     @ r0 the editor's stream, r1 the request {+0xc seq}
    push {r4-r10, lr}
    sub sp, #8                      @ [sp] the reply's bytes
    mov r4, r0
    mov r5, r1
    adr.w r6, build_info_slots
    adr.w r7, build_info_reply
    ldr r8, =SLOTS                  @ info.inc comes last, so its numbers come from the pool
1:  cmp r8, #0
    beq 2f
    ldmia r6!, {r0-r3}              @ offset, ID, max, default
    mov r9, r0
    mov r0, r1
    mov r1, r2
    mov r2, r3
    bl hxtra_setting_get
    rev r0, r0                      @ a uint32 is big-endian
    str r0, [r7, r9]                @ unaligned: the M4 takes it
    sub r8, r8, #1
    b 1b
2:  ldr r0, =REPLY_LEN
    str r0, [sp]
    mov r0, r4
    ldrh r1, [r5, #0xc]
    movs r2, #0
    mov r3, r7
    ldr r12, =USB_REPLY
    blx r12
    add sp, #8
    pop {r4-r10, pc}

.ltorg
HXTRA_SETTING_GET
.include "info.inc"
