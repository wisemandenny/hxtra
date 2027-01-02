@ edit_keep.s - Edit Keep on the HX Stomp: the knobs HXtra adds to stock models keep their values when HX Edit writes the whole
@ preset. The HX Stomp XL's module is edit_keep_xl.s.
@ HX Edit writes the edit buffer whole (editor command 0x15) when a drag makes another block change places, from its own copy,
@ in which a block has only the knobs HX Edit's model list gives it: its record's first list is shorter than the model's, and the
@ load leaves the knobs past it at their defaults (docs/research/features/edit-keep.md).
@ ek_arm, before 0x15's rebuild of the preset (the call of 0x28df1fa4 at 0x28df204c, where 0x28df2038 holds the block model's
@ lock, which nests: nobody changes a block between the notes and the rebuild): for each block cell of the two rows it
@ notes the block's model and the values of its first list, read one by one: as many as the block's info counts (+0x1c, the
@ model's count, which a preset holds as the first list's). The read is the one below the MIDI block's (0x28e1128c), asked not
@ to follow a tempo pair: the MIDI block's own (0x28e11338) sends a time's index to its note value's while the sync switch is
@ on, and does so from the parameter slot's description before it looks at the count, so the slot right after the list, left by
@ the model the block object held before, could give one value more (docs/research/features/edit-keep.md).
@ ek_plan, before the blocks are applied (the call of 0x28e024e0 at 0x28deb1d4, r2 the decoded image: a record for each grid
@ position, 0x122 bytes each from the image's + 1): while armed, it takes back every note it gave before (a rebuild that applies
@ its blocks twice plans twice) and gives each cell's effect record (type 6: the model's preset
@ ID at +6, its values' count at +0x10, its first list's at +0x11, the values as {u8 type, u32 value} from +0x12) the note it
@ will take values from: in the cells' order, the first note of its model not given yet whose values are the record's as far as
@ the record's first list goes. So a block keeps its own values wherever it went, and blocks of one model with the same stock
@ values keep theirs in their order. A record no note holds (a stock knob changed in the write, an imported or pasted preset)
@ gets none and is left alone: a block never takes another's values.
@ ek_apply, before 0x28e0cc80(model, &{kind, cell}, record), which applies one block's record: while armed, an effect's record
@ (kind 6) whose first list is shorter than its cell's note gets the noted values past its own put in, its second list moved up,
@ and both counts raised. The note is the cell's however often and in whatever order the cells are applied; a record applied
@ at a cell that is not its own in the image (the loader applies a second row's record at its column's first-row cell too,
@ from 0x28e0cb66, inside that record's own apply) is left as it is.
@ ek_disarm, after the rebuild.
@ Position independent, assembled by tools/m4asm.py.
.syntax unified
.thumb

.include "keep.inc"                 @ the stock functions, from tools/features/edit_keep.py STOMP, which asserts their bytes:
                                    @ CONTEXT () -> the block model's context
                                    @ BLOCK_INFO (context, position, &info[0x34]): < 0 for none; the model's preset ID at info + 1,
                                    @   its first list's count at info + 0x1c
                                    @ PARAM_READ (context, position, &{-2, index, u8 list}[0x30], &{u8 type, u32 value},
                                    @   [sp] 0, [sp + 4] 0, [sp + 8] follow a tempo pair, [sp + 12] 1): < 0 past the list
                                    @ MEMSET (dst, byte, count)
.equ FIRST, 24                      @ the most values of a first list noted: an added knob past them keeps its default
.equ NOTE, 4 + 5 * FIRST            @ a note: u16 the preset ID, u8 its first list's count, u8 given to a record, the values
.equ NOTES, 16                      @ a note for each cell: row A's eight (grid positions 1..8), then row B's (11..18)
.equ MOST, 48                       @ the most values a record may hold after the change (its buffer is 0x122 bytes)
.equ ENTRY, 0x122                   @ a grid position's record in the decoded image
.equ NONE, 0xff

.macro CALL fn
    ldr r12, =\fn
    blx r12
.endm

.thumb_func
ek_arm:
    push {r4-r11, lr}
    sub sp, #0x7c                   @ +0..+0xc the read's stack arguments; +0x10 the request (0x30); +0x40 the value; +0x48 the info (0x34)
    adr.w r4, ek_notes
    movs r5, #0                     @ the cell
1:  cmp r5, #8                      @ positions 1..8 (row A) and 11..18 (row B)
    ite lo
    addlo r6, r5, #1
    addhs r6, r5, #3
    movs r0, #0
    strh r0, [r4]
    strb r0, [r4, #2]
    add r0, sp, #0x48
    movs r1, #0
    movs r2, #0x34
    CALL MEMSET
    CALL CONTEXT
    mov r1, r6
    add r2, sp, #0x48
    CALL BLOCK_INFO
    cmp r0, #0
    blt 4f
    ldrb.w r0, [sp, #0x49]
    ldrb.w r1, [sp, #0x4a]
    orr r0, r0, r1, lsl #8
    strh r0, [r4]
    ldr r8, [sp, #0x64]             @ the first list's count (info + 0x1c)
    cmp r8, #FIRST
    it hi
    movhi r8, #FIRST
    movs r7, #0                     @ the value's index
2:  cmp r7, r8
    bhs 3f
    add r0, sp, #0x10
    movs r1, #0
    movs r2, #0x30
    CALL MEMSET
    movs r0, #0
    str r0, [sp]
    str r0, [sp, #4]
    str r0, [sp, #8]                @ the index asked for, not its tempo pair's
    movs r0, #1
    str r0, [sp, #12]
    mvn r0, #1                      @ -2: a parameter by its index, in the first list
    str r0, [sp, #0x10]
    str r7, [sp, #0x14]
    CALL CONTEXT
    mov r1, r6
    add r2, sp, #0x10
    add r3, sp, #0x40
    CALL PARAM_READ
    cmp r0, #0
    blt 3f
    add r0, r7, r7, lsl #2
    adds r0, #4
    add r0, r4
    add r1, sp, #0x40
    ldr r2, [r1]                    @ the type and three bytes of the value
    str r2, [r0]
    ldrb r2, [r1, #4]
    strb r2, [r0, #4]
    adds r7, #1
    b 2b
3:  strb r7, [r4, #2]
4:  adds r4, #NOTE
    adds r5, #1
    cmp r5, #NOTES
    blo 1b
    adr.w r0, ek_armed
    movs r1, #1
    strb r1, [r0]
    add sp, #0x7c
    pop {r4-r11, pc}

.thumb_func
ek_disarm:
    adr.w r1, ek_armed
    movs r2, #0
    strb r2, [r1]
    bx lr

@ ek_plan(context, path, image): before 0x28e024e0
.thumb_func
ek_plan:
    adr.w r3, ek_armed
    ldrb r3, [r3]
    cmp r3, #0
    it eq
    bxeq lr
    push {r4-r10, lr}
    adds r2, #1                     @ a position's record is at this + ENTRY * position
    adr.w r3, ek_records
    str r2, [r3]
    adr.w r3, ek_cells              @ no note is given yet
    adr.w r4, ek_notes
    movs r0, #NONE
    movs r1, #0
    movs r5, #NOTES
8:  strb r0, [r3], #1
    strb r1, [r4, #3]
    adds r4, #NOTE
    subs r5, #1
    bne 8b
    movs r5, #0                     @ the cell
1:  cmp r5, #8
    ite lo
    addlo r0, r5, #1
    addhs r0, r5, #3
    mov.w r1, #ENTRY
    mla r6, r0, r1, r2              @ the cell's record
    ldrb r0, [r6]
    cmp r0, #6
    bne 6f
    ldrb r0, [r6, #8]
    ldrb r1, [r6, #9]
    orrs r0, r1
    bne 6f                          @ not a model a note holds
    ldrb r7, [r6, #6]               @ the preset ID, unaligned
    ldrb r1, [r6, #7]
    orr r7, r7, r1, lsl #8
    ldrb.w r8, [r6, #0x11]          @ the record's first list's count
    add r9, r8, r8, lsl #2          @ its bytes
    adr.w r4, ek_notes
    movs r10, #0                    @ the note's number
2:  ldrh r0, [r4]
    cmp r0, r7
    bne 5f
    ldrb r0, [r4, #3]
    cbnz r0, 5f
    ldrb r0, [r4, #2]
    cmp r0, r8
    blo 5f
    movs r1, #0
3:  cmp r1, r9
    bhs 4f
    add r0, r6, r1
    ldrb.w r12, [r0, #0x12]
    add r0, r4, r1
    ldrb r0, [r0, #4]
    adds r1, #1
    cmp r0, r12
    beq 3b
    b 5f
4:  movs r0, #1
    strb r0, [r4, #3]
    adr.w r3, ek_cells
    strb.w r10, [r3, r5]
    b 6f
5:  adds r4, #NOTE
    add r10, #1
    cmp r10, #NOTES
    blo 2b
6:  adds r5, #1
    cmp r5, #NOTES
    blo 1b
    pop {r4-r10, pc}

@ ek_apply(model, &{u8 kind, u32 cell}, record): before 0x28e0cc80
.thumb_func
ek_apply:
    adr.w r3, ek_armed
    ldrb r3, [r3]
    cmp r3, #0
    it eq
    bxeq lr
    ldrb r3, [r2]
    cmp r3, #6
    it ne
    bxne lr
    ldrb r3, [r1]
    cmp r3, #6                      @ an effect's cell: 0..7 row A's, 8..15 row B's
    it ne
    bxne lr
    ldr r3, [r1, #4]
    cmp r3, #NOTES
    it hs
    bxhs lr
    cmp r3, #8
    ite lo
    addlo r0, r3, #1
    addhs r0, r3, #3
    mov.w r12, #ENTRY
    mul r0, r0, r12
    adr.w r12, ek_records
    ldr.w r12, [r12]
    add r0, r12
    cmp r0, r2                      @ the image's record of this cell, the one its note was given to: the loader applies a
    it ne                           @ second row's record at its column's first-row cell too, inside its own apply
    bxne lr
    adr.w r0, ek_cells
    ldrb r3, [r0, r3]
    cmp r3, #NONE
    it eq
    bxeq lr
    push {r4-r8, lr}
    adr.w r4, ek_notes
    movs r0, #NOTE
    mla r4, r3, r0, r4              @ the cell's note
    ldrb r0, [r2, #6]               @ the record is still the one the note was given to
    ldrb r1, [r2, #7]
    orr r0, r0, r1, lsl #8
    ldrh r1, [r4]
    cmp r0, r1
    bne 9f
    ldrb r1, [r2, #8]
    ldrb r3, [r2, #9]
    orrs r1, r3
    bne 9f
    ldrb r5, [r2, #0x10]            @ the record's values
    ldrb r6, [r2, #0x11]            @ its first list's
    ldrb r7, [r4, #2]               @ the noted first list's
    cmp r6, r5
    bhi 9f
    subs r8, r7, r6                 @ the values to put in
    ble 9f
    add r0, r5, r8
    cmp r0, #MOST
    bhi 9f
    add r3, r2, #0x12
    add r0, r5, r5, lsl #2
    add r0, r3                      @ the values' end
    add r1, r6, r6, lsl #2
    add r1, r3                      @ where the second list starts, and the new values go
    add r12, r8, r8, lsl #2         @ the bytes it moves up by
4:  cmp r0, r1
    bls 5f
    ldrb lr, [r0, #-1]!
    strb.w lr, [r0, r12]
    b 4b
5:  add r0, r6, r6, lsl #2
    adds r0, #4
    add r0, r4                      @ the noted values from the record's first count on
6:  ldrb lr, [r0], #1
    strb lr, [r1], #1
    subs r12, #1
    bne 6b
    add r5, r8
    strb r5, [r2, #0x10]
    strb r7, [r2, #0x11]
9:  pop {r4-r8, pc}

.ltorg
.balign 4
ek_armed:
    .byte 0
.balign 4
ek_records:                         @ where the image's records start, as ek_plan saw them
    .word 0
ek_cells:                           @ for each cell, the number of the note its record takes values from, or NONE
    .space NOTES, NONE
.balign 4
ek_notes:
    .space NOTE * NOTES
.balign 4
