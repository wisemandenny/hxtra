@ setlists.s - eight setlists (tools/features/setlists.py). The preset load takes setlist 0 from every caller of the stock's one
@ setlist as "the current setlist", and setlist | EXPLICIT as that setlist; HX Edit's load and a Program Change after CC 32 choose
@ one explicitly, and the LED tick then stores it in the Setlist setting. The tick also follows the setting: a new value (and the
@ saved one, at boot) queues a load of the current preset number in that setlist, through the pending load MIDI Program Change uses.
@ Global Settings > Setlists (Off by default), which the tick copies into sl_data: Off, every hook does as the stock (one setlist).
@ The Upper Knob's press on Home opens the preset list as a list of the eight setlists by name (sl_open): a turn moves, a press opens
@ that setlist's presets (loading its first preset), ACTION renames it in the stock Save screen (a fifth mode, 4). Setlist 1's name is
@ the stock one; 2..8 are kept in Globals file 6. The stock UI's calls that pass setlist 0 for "the one setlist" (preset names, the
@ Save screen's save, the preset list's reorder) are given the current setlist.
.syntax unified
.thumb
.include "hxtra.inc"
.include "usb.inc"                  @ CMD: the setlist names' command, this feature's line in tools/usb_commands.py
.include "load.inc"                 @ STOCK_LOAD and the stock preset list functions, past their moved prologues
.include "place.inc"                @ SL_BPM and BPM Display's values the page icon's place depends on (tools/features/setlists.py)
.equ CUR, 0x2822a2e4                @ the current setlist
.equ CACHE_LOCK, 0x2822a2dc         @ the setlist directory cache's mutex
.equ CACHE_DIR, 0x2822d2d0          @ the cache: 126 entries of 0x24 bytes, {preset file ID, name}
.equ CACHE_ID, 0x2822d2cc           @ the setlist the cache holds; 0x7e: none
.equ SETLIST_FS, 0x2822e508         @ the setlist store
.equ NEW_PRESET, 0x28e3a8a4         @ "New Preset"
.equ MUTEX_LOCK, 0x28e24c01
.equ MUTEX_UNLOCK, 0x28e24bb1
.equ LOAD_SETLIST, 0x28df0dbd       @ (setlist, 1) -> 0, or -7 when its file is missing
.equ MEMSET, 0x28e24b79             @ (dst, byte, n)
.equ STRCPY, 0x28daad95             @ (dst, src): the preset name copy
.equ WRITE_FLAG, 0x28df331d         @ () -> the flag the setlist write takes
.equ WRITE_SETLIST, 0x28def69d      @ (dir, 0, count, 1; setlist, store, 0x804, flag, 0): writes a setlist file
.equ INIT_TAIL, 0x28df0a19
.equ GET_REF, 0x28df024d            @ (out) -> {setlist, preset} of the current preset
.equ BUSY, 0x28d95fbd               @ () -> nonzero while a pending load may not be queued
.equ CRIT_IN, 0x28e24a91
.equ CRIT_OUT, 0x28e249a9
.equ KICK, 0x28d96801               @ (PEND_KICK): wakes the MIDI task for a pending load
.equ PEND_SET, 0x281ccaf8           @ the pending load: setlist, preset, then PEND_FLAG set
.equ PEND_SLOT, 0x281ccaf4
.equ PEND_KICK, 0x281ccb84
.equ PEND_FLAG, 0x281ccb7f
.equ GLOBALS, 0x2822a2bc            @ the Globals store's cache (SetlistDirectory is its file 3)
.equ NAMES_FILE, 6                  @ the Globals file the names of setlists 2..8 are kept in
.equ STOCK_NAME, 0x2822a2ec         @ setlist 1's name, in the stock SetlistDirectory
.equ RENAME_STOCK, 0x28df11c5       @ (setlist, name): renames setlist 1 and saves SetlistDirectory
.equ WRITE_DIR, 0x28def791          @ (entries, count, 0, file; store, 0x10): writes a directory file
.equ READ_FILE, 0x28def62d          @ (0, file, store, 0x10; buffer, size) -> bytes read
.equ PARSE_DIR, 0x28def589          @ (buffer, size, callback, context)
.equ DIR_ENTRY, 0x28df0c0d          @ the parse callback: context +0x30 entries, +0x38 count, +0x3c index
.equ STRLEN, 0x28daad1d
.equ STRNCPY, 0x28daadb1            @ (dst, src, n)
.equ MEMCPY, 0x28e24c79             @ (dst, src, n)
.equ WLOCK, 0x28e24971              @ the widget lock
.equ WUNLOCK, 0x28e24ae9
.equ LIST_TEXT, 0x28e24c89          @ (list, row, text)
.equ LIST_SEL, 0x28e24a39           @ (list, row): the highlighted row
.equ ROW_FMT, 0x28d968c5            @ (name, out, 2 highlighted or 3, width; max): a list row's text
.equ RECT_VIS, 0x28e24b01
.equ IMG_VIS, 0x28e24a99
.equ TEXT_VIS, 0x28e24bc9
.equ TEXT_SET, 0x28e24bc1           @ (widget, text, len)
.equ REDRAW, 0x28db8509             @ (list B, list A)
.equ SET_VIEW, 0x28d96321
.equ SET_PANEL, 0x28d9638d
.equ PANEL_IS, 0x28d96149           @ (panel) -> 1 when it is shown
.equ GET_CUR_REF, 0x28df0249        @ (&setlist, &preset, name)
.equ SAVE_VIEW, 0x2812be04          @ the Save screen: +0x24 mode, +0x28 its argument, +0x38 and +0x624 the name
.equ NAME_GET, 0x28df1249           @ (setlist, preset, default) -> the preset's name
.equ SAVE_PRESET, 0x28df0471        @ (setlist, preset, name)
.equ SWAP_PRESETS, 0x28df05c5       @ (&{setlist, preset}, &{setlist, preset})
.equ NAME_SET, 0x28dc5fb9           @ (text): the Save screen's name of the preset at that location
.equ SAVE_OK_TABLE, 0x28dcae7f      @ the Save screen's OK: the stock modes' table
.equ SAVE_OK_NONE, 0x28dcaded
.equ SAVE_OK_BACK, 0x28dcaf7b       @ leaves the Save screen
.equ USB_REGISTER, 0x28e165f1       @ (command, &{first, then, 0}): the editor service's command table
.equ USB_NO_PARAMS, 0x28e19205      @ () -> 0: the commands' second step, unused
.equ USB_REPLY, 0x28e15b31          @ (stream, seq, status, result, [sp] its bytes): a whole reply
.equ USB_BAD, -3                    @ a request the editor service answers with its error reply
.equ REPLY, 0x28e15e6d              @ command 0x14's reply
.equ SAME_PRESET, 0x28df0245        @ (setlist, preset) -> 1 when that is the current preset
.equ CRIT_OUT_FN, 0x28e249a9        @ CRIT_OUT, for a tail call
.equ PNUM, 0x2812ab10               @ the top view's (0x2812aae0) preset number: a text widget, centred on x 160, its top at y 237
.equ FILL, 0x100017e9               @ (fb, x, y, w; h, colour, anchor): anchor 0 puts x, y at the bottom left
.equ DRAW_TEXT, 0x28db7aa5          @ (fb, text, length, x; y, font, colour, anchor, mode): mode 1 draws only the glyphs' pixels
.equ TAG_FONT, 2                    @ hx28_boldFont: the digits 13..15 px wide (1: 8), ink rows 5..25 of the cell from its bottom
.equ TAG_X, 210                     @ the sheet, a set list on paper: as tall as the snapshot camera (rows 202..236), centred in the
.equ TAG_W, 40                      @ gap between the preset number (to x 196) and the camera (from x 262), clear of BPM Display's
.equ TAG_H, 35                      @ tempo at the top left; its 1 px edge the camera's grey, its top right corner folded down
.equ TAG_FOLD, 8                    @ the fold's side
.equ TAG_FOLD_DX, TAG_W - TAG_FOLD
.equ TAG_LEFT_X, 70                 @ BPM Display's dot at Right takes TAG_X; 5 px past the widest tempo that leaves room, 6 before the number
.equ WHITE, 0xffffff
.equ GREY, 0x838583                 @ the camera's outline
.equ PL_PANEL, 0xd                  @ the preset list's panel
.equ SETLISTS, 8
.equ PRESETS, 126
.equ EXPLICIT, 0x100
.equ ENTRY, 0x24                    @ a directory entry: {u32 id, name}
.equ SL_WAIT, 3000                  @ ms after the LED task starts before the first poll, so the boot preset has loaded
.equ SL_EVERY, 50                   @ ms between polls

.macro DEST rd                      @ rd = the setlist the Save screen saves into: the one its Upper Knob picked, else the current one
    adr.w \rd, sl_dest
    ldr \rd, [\rd]
    subs \rd, \rd, #1
    bpl 77f
    ldr \rd, =CUR
    ldr \rd, [\rd]
77:
.endm

.macro EN rd                        @ rd = 1 while Setlists is On (the tick's copy of the setting), 0 and Z set while Off
    adr.w \rd, sl_data
    ldr \rd, [\rd, #0xc]
    cmp \rd, #0
.endm

.macro CALL fn
    ldr ip, =\fn
    blx ip
.endm

.thumb_func
sl_boot:                            @ the end of the setlist init: the names of setlists 2..8 (creating them waits for an On load)
    push {r4, lr}
    ldr r0, =CACHE_LOCK
    CALL MUTEX_LOCK
    bl sl_read_names
    ldr r0, =CACHE_LOCK
    CALL MUTEX_UNLOCK
    pop {r4, lr}
    ldr ip, =INIT_TAIL
    bx ip

sl_create:                          @ setlists 2..8 without a file get 126 empty presets, under the directory cache's lock
    push {r4-r8, lr}
    sub sp, #0x18
    ldr r0, =CACHE_LOCK
    CALL MUTEX_LOCK
    movs r4, #1
1:  mov r0, r4
    movs r1, #1
    CALL LOAD_SETLIST
    cmn r0, #7
    bne 3f
    ldr r5, =CACHE_DIR
    mov r0, r5
    movs r1, #0
    movw r2, #0x11b8
    CALL MEMSET
    movs r6, #0
    movs r7, #PRESETS
    mul r8, r4, r7                  @ setlist N's presets are files N*126 ..
2:  add r0, r8, r6
    str r0, [r5]
    adds r0, r5, #4
    ldr r1, =NEW_PRESET
    CALL STRCPY
    adds r5, #0x24
    adds r6, #1
    cmp r6, #PRESETS
    bne 2b
    CALL WRITE_FLAG
    str r0, [sp, #0xc]
    str r4, [sp]
    ldr r1, =SETLIST_FS
    str r1, [sp, #4]
    movw r1, #0x804
    str r1, [sp, #8]
    movs r1, #0
    str r1, [sp, #0x10]
    ldr r0, =CACHE_DIR
    movs r1, #0
    movs r2, #PRESETS
    movs r3, #1
    CALL WRITE_SETLIST
3:  adds r4, #1
    cmp r4, #SETLISTS
    bne 1b
    ldr r0, =CACHE_ID
    movs r1, #0x7e
    str r1, [r0]
    adr.w r0, sl_data
    movs r1, #1
    str r1, [r0, #0x10]             @ made
    ldr r0, =CACHE_LOCK
    CALL MUTEX_UNLOCK
    add sp, #0x18
    pop.w {r4-r8, pc}

sl_read_names:                      @ the names of setlists 2..8 from their Globals file, when there is one
    push {r4, lr}
    sub sp, #0x48
    adr.w r0, sl_names
    movs r1, #0
1:  str r1, [r0], #ENTRY            @ each entry's ID is its setlist
    adds r1, #1
    cmp r1, #SETLISTS + 1
    bne 1b
    adr.w r0, sl_rbuf
    str r0, [sp]
    mov r0, #0x200
    str r0, [sp, #4]
    movs r0, #0
    movs r1, #NAMES_FILE
    ldr r2, =GLOBALS
    movs r3, #0x10
    CALL READ_FILE
    cmp r0, #0
    ble 9f
    add r3, sp, #8
    adr.w r1, sl_names
    str r1, [r3, #0x30]
    movs r1, #ENTRY
    str r1, [r3, #0x34]
    movs r1, #SETLISTS
    str r1, [r3, #0x38]
    movs r1, #0
    str r1, [r3, #0x3c]
    adr.w r0, sl_rbuf
    mov r1, #0x200
    ldr r2, =DIR_ENTRY
    CALL PARSE_DIR
9:  add sp, #0x48
    pop {r4, pc}

.thumb_func
sl_count:                           @ the setlist count: 8 while Setlists is On, else the stock's 1
    EN r0
    ite ne
    movne r0, #SETLISTS
    moveq r0, #1
    bx lr

.thumb_func
sl_load:                            @ the preset load (r0 setlist, r1 preset): 0 is the current setlist, setlist | EXPLICIT that one
    EN r2
    beq 3f                          @ Off: setlist 1, as the stock's min(setlist, 0)
    cbz r0, 1f
    tst r0, #EXPLICIT
    beq 2f
    bic r0, r0, #EXPLICIT
    b sl_explicit
1:  ldr r0, =CUR
    ldr r0, [r0]
2:  ldr ip, =STOCK_LOAD
    bx ip
3:  movs r0, #0
    b 2b

.thumb_func
sl_explicit:                        @ a load of setlist r0 chosen by HX Edit, a CC 32 and Program Change, the list or a save: the tick
    adr.w r2, sl_data               @ stores it; one before sl_post's creates the missing setlists first
    adds r3, r0, #1
    str r3, [r2, #8]
    ldr r3, [r2, #0xc]
    cbz r3, 1f
    ldr r3, [r2, #0x10]
    cbnz r3, 1f
    push {r0, r1, r2, lr}
    bl sl_create
    pop {r0, r1, r2, lr}
1:  ldr ip, =STOCK_LOAD
    bx ip

.thumb_func
sl_hx_edit:                         @ for command 0x14's reply (its r0..r3 and [sp]) before its load of [sp, #0x20], [sp, #0x24]:
    ldr ip, [sp, #0x20]             @ the setlist HX Edit sent is explicit, setlist 1 too
    orr ip, ip, #EXPLICIT
    str ip, [sp, #0x20]
    ldr ip, =REPLY
    bx ip

.thumb_func
sl_cc:                              @ before the CC handler (r0 CC, r1 value): CC 32's 0..7 choose the setlist of the next Program Change
    cmp r0, #32
    bne 1f
    cmp r1, #SETLISTS
    bhs 1f
    EN r2
    beq 1f
    adr.w r2, sl_data
    adds r3, r1, #1
    str r3, [r2, #0x14]
1:  bx lr

.thumb_func
sl_pc_same:                         @ for the Program Change's test (0, preset) of the current preset: in CC 32's setlist, if one is due
    adr.w r3, sl_data
    ldr r0, [r3, #0x14]
    subs r0, #1
    bpl 1f
    ldr r0, =CUR
    ldr r0, [r0]
1:  ldr ip, =SAME_PRESET
    bx ip

.thumb_func
sl_pc:                              @ for the Program Change's CRIT_OUT (r0 kept for it) after it wrote the pending load (0, preset):
    adr.w r3, sl_data               @ CC 32's setlist, explicit, if one is due
    ldr r1, [r3, #0x14]
    cbz r1, 1f
    movs r2, #0
    str r2, [r3, #0x14]
    subs r1, #1
    orr r1, r1, #EXPLICIT
    ldr r2, =PEND_SET
    str r1, [r2]
1:  ldr ip, =CRIT_OUT_FN
    bx ip

sl_queue:                           @ r0 setlist | EXPLICIT -> r0 0 when the load of its current preset number is queued
    push {r4, lr}
    sub sp, #8
    mov r4, r0
    mov r0, sp
    CALL GET_REF
    ldr r1, [sp, #4]
    mov r0, r4
    add sp, #8
    pop {r4, lr}

sl_queue_at:                        @ r0 setlist | EXPLICIT, r1 preset -> r0 0 when its load is queued
    push {r4, r5, r6, lr}
    mov r4, r0
    mov r5, r1
    CALL BUSY
    cbnz r0, 1f
    CALL CRIT_IN
    ldr r2, =PEND_SET
    str r4, [r2]
    ldr r2, =PEND_SLOT
    str r5, [r2]
    CALL CRIT_OUT
    ldr r0, =PEND_KICK
    CALL KICK
    ldr r2, =PEND_FLAG
    movs r1, #1
    strb r1, [r2]
    movs r0, #0
1:  pop {r4, r5, r6, pc}

.thumb_func
sl_tick:                            @ after the LED task's 1 ms sleep
    push {r4, lr}
    adr.w r4, sl_data
    ldr r0, [r4]
    adds r0, #1
    movw r1, #(SL_WAIT + SL_EVERY)
    cmp r0, r1
    bhs 1f
    str r0, [r4]
    pop {r4, pc}
1:  movw r0, #SL_WAIT
    str r0, [r4]
    bl sl_follow
    pop.w {r4, lr}

sl_poll:
    push {r4, r5, r6, lr}
    adr.w r4, sl_data
    movs r0, #SETTING_SETLISTS_ENABLED
    movs r1, #SETTING_SETLISTS_ENABLED_MAX
    movs r2, #SETTING_SETLISTS_ENABLED_DEFAULT
    bl hxtra_setting_get
    ldr r1, [r4, #0xc]
    cmp r0, r1
    beq 5f
    mov r6, r0
    str r6, [r4, #0xc]              @ before the queue: the load it queues sees the new state
    cbnz r6, 4f
    movs r0, #0                     @ turned Off: back to setlist 1 at the current preset number, if elsewhere
    str r0, [r4, #0x14]
    ldr r0, =CUR
    ldr r0, [r0]
    cbz r0, 9f
    movs r0, #EXPLICIT
    bl sl_queue
    cbz r0, 9f
    movs r0, #1                     @ not now: the next poll tries again
    str r0, [r4, #0xc]
    b 9f
4:  movs r0, #0xff                @ turned On (or On at boot): the setting is followed as at boot, so its setlist loads only
    str r0, [r4, #4]                @ when it is not the current one; the 100 Hz tick creates any missing setlists (sl_post)
    b 1f
5:  cbnz r0, 7f
    str r0, [r4, #8]                @ Off: nothing to store
    b 9f
7:  ldr r0, [r4, #8]                @ an explicit choice + 1
    cbz r0, 1f
    movs r1, #0
    str r1, [r4, #8]
    subs r5, r0, #1
    str r5, [r4, #4]
    movs r0, #SETTING_SETLISTS_CURRENT
    mov r1, r5
    bl hxtra_setting_set
    pop {r4, r5, r6, pc}
1:  movs r0, #SETTING_SETLISTS_CURRENT
    movs r1, #SETTING_SETLISTS_CURRENT_MAX
    movs r2, #SETTING_SETLISTS_CURRENT_DEFAULT
    bl hxtra_setting_get
    ldr r1, [r4, #4]
    cmp r0, r1
    beq 9f
    mov r5, r0
    ldr r1, =CUR
    ldr r1, [r1]
    cmp r0, r1
    beq 2f
    orr r0, r5, #EXPLICIT
    bl sl_queue
    cbnz r0, 9f                     @ not now: the next poll tries again
2:  str r5, [r4, #4]
9:  pop {r4, r5, r6, pc}

.thumb_func
sl_post:                            @ before the key-queue drain task posts an event (r0): the 100 Hz tick (class 3), while On, creates setlists 2..8
    ldrb r1, [r0]                   @ once a boot, on the drain task's 4 KB stack (0x281f5df4), with no preset load
    cmp r1, #3
    it ne
    bxne lr
    adr.w r1, sl_data
    ldr r2, [r1, #0xc]
    cbz r2, 1f
    ldr r2, [r1, #0x10]
    cbnz r2, 1f
    push {r0, lr}
    bl sl_create
    pop {r0, pc}
1:  bx lr

@ ---- the stock UI's setlist 0 is the current setlist ----

.thumb_func
sl_name_cur:                        @ for a call of the preset name getter (0, preset, default)
    ldr r0, =CUR
    ldr r0, [r0]
    ldr ip, =NAME_GET
    bx ip

.thumb_func
sl_swap_cur:                        @ for the preset list's reorder (&{0, a}, &{0, b})
    ldr r2, =CUR
    ldr r2, [r2]
    str r2, [r0]
    str r2, [r1]
    ldr ip, =SWAP_PRESETS
    bx ip

@ ---- the setlist list ----

sl_name:                            @ r0 setlist -> r0 its name ("Setlist N" when it has none)
    push {r4, lr}
    mov r4, r0
    cbnz r0, 1f
    ldr r0, =STOCK_NAME
    b 2f
1:  adr.w r1, sl_names
    movs r2, #ENTRY
    mla r0, r4, r2, r1
    adds r0, #4
2:  ldrb r1, [r0]
    cbnz r1, 9f
    adr.w r0, sl_default
    adds r1, r4, #'1'
    strb r1, [r0, #8]
9:  pop {r4, pc}

.thumb_func
sl_open:                            @ for the Home view's request for the preset list (r0 its view): it opens as the setlist list
    EN r2
    beq 9f                          @ Off: the stock preset list
    adr.w r2, sl_ui
    movs r3, #1
    strb r3, [r2]                   @ the mode
    movs r3, #0
    strb r3, [r2, #3]               @ no refresh due
    ldr r3, =CUR
    ldr r3, [r3]
    strb r3, [r2, #1]               @ the highlighted setlist
    subs r3, #1                     @ one setlist above it shows, when the list can scroll that far
    it mi
    movmi r3, #0
    cmp r3, #SETLISTS - 4
    it gt
    movgt r3, #SETLISTS - 4
    strb r3, [r2, #2]               @ the top row's setlist
9:  ldr ip, =SET_VIEW
    bx ip

.thumb_func
sl_populate:                        @ the preset list's rows (r0 its view)
    adr.w r2, sl_ui
    ldrb r3, [r2]
    cbnz r3, sl_fill
    ldr ip, =POPULATE_STOCK
    bx ip

sl_fill:                            @ r0 the preset list: its four rows show setlists
    push {r4-r8, lr}
    sub sp, #0x28
    mov r6, r0
    adr.w r7, sl_ui
    CALL WLOCK
    movs r5, #0
1:  ldrb r4, [r7, #2]
    add r4, r5                      @ the row's setlist
    mov r0, r4
    bl sl_name
    ldrb r3, [r7, #1]
    cmp r3, r4
    ite eq
    moveq r2, #2
    movne r2, #3
    movs r3, #0x11
    str r3, [sp]
    add r1, sp, #8
    movs r3, #0xfb
    CALL ROW_FMT
    adr.w r2, sl_numbers
    add r2, r2, r4, lsl #1
    mov r1, r5
    add r0, r6, #0x84
    CALL LIST_TEXT
    add r2, sp, #8
    mov r1, r5
    add r0, r6, #0xb4
    CALL LIST_TEXT
    ldrb r3, [r7, #1]
    cmp r3, r4
    bne 2f
    mov r1, r5
    add r0, r6, #0x84
    CALL LIST_SEL
    mov r1, r5
    add r0, r6, #0xb4
    CALL LIST_SEL
2:  adds r5, #1
    cmp r5, #4
    bne 1b
    addw r0, r6, #0x5e0             @ the scroll marker and its arrows, sized for 126 presets
    movs r1, #0
    CALL RECT_VIS
    addw r0, r6, #0x548
    movs r1, #0
    CALL IMG_VIS
    addw r0, r6, #0x56c
    movs r1, #0
    CALL IMG_VIS
    CALL WUNLOCK
    add sp, #0x28
    pop {r4-r8, pc}

.thumb_func
sl_labels:                          @ the preset list's knob labels (r0 its view): in the setlist list, only the ACTION hint
    adr.w r2, sl_ui
    ldrb r3, [r2]
    cbnz r3, 1f
    ldr ip, =LABELS_STOCK
    bx ip
1:  push {r4, r5, r6, lr}
    mov r4, r0
    CALL WLOCK
    adr.w r5, sl_hidden
2:  ldrh r0, [r5], #2
    cbz r0, 3f
    add r0, r4
    movs r1, #0
    CALL IMG_VIS
    b 2b
3:  ldrh r0, [r5], #2
    cbz r0, 4f
    add r0, r4
    movs r1, #0
    CALL TEXT_VIS
    b 3b
4:  adr.w r0, sl_hint
    CALL STRLEN
    mov r2, r0
    adr.w r1, sl_hint
    addw r0, r4, #0x850
    CALL TEXT_SET
    addw r0, r4, #0x850
    movs r1, #1
    CALL TEXT_VIS
    CALL WUNLOCK
    pop {r4, r5, r6, pc}

.thumb_func
sl_turn:                            @ the preset list's turn listener (r0 event, r1 view): the Upper Knob moves the highlight
    adr.w r2, sl_ui
    ldrb r3, [r2]
    cbnz r3, 1f
    ldr ip, =TURN_STOCK
    bx ip
1:  ldrb r3, [r0, #1]
    cmp r3, #3
    bne 9f
    push {r4, r5, r6, lr}
    mov r6, r1
    ldr r0, [r0, #4]                @ the turn, by its sign as the stock's Upper Knob case reads it
    mov r4, r2
    ldrb r5, [r4, #1]
    cmp r0, #0
    ble 2f
    cmp r5, #SETLISTS - 1
    bhs 8f
    adds r5, #1
    b 3f
2:  beq 8f
    cbz r5, 8f
    subs r5, #1
3:  strb r5, [r4, #1]
    ldrb r2, [r4, #2]
    cmp r5, r2
    bhs 4f
    mov r2, r5                      @ scrolled above the top row
    b 5f
4:  adds r3, r2, #3
    cmp r5, r3
    bls 5f
    subs r2, r5, #3                 @ below the bottom row
5:  strb r2, [r4, #2]
    mov r0, r6
    bl sl_fill
    movs r0, #1
    movs r1, #0
    CALL REDRAW
8:  pop {r4, r5, r6, pc}
9:  bx lr

.thumb_func
sl_key:                             @ the preset list's key listener (r0 event, r1 view): an Upper or Lower Knob press opens the setlist
    adr.w r2, sl_ui
    ldrb r3, [r2]
    cbnz r3, 1f
    ldr ip, =KEY_STOCK
    bx ip
1:  ldr r3, [r0, #4]
    cmp r3, #1
    bne 9f
    ldrb r3, [r0, #1]
    subs r3, #3
    cmp r3, #1
    bhi 9f
    push {r4, r5, r6, lr}
    mov r6, r1
    mov r4, r2
    ldrb r5, [r4, #1]
    ldr r0, =CUR
    ldr r0, [r0]
    cmp r0, r5
    beq 2f
    orr r0, r5, #EXPLICIT           @ another setlist: its first preset
    movs r1, #0
    bl sl_queue_at
    cbnz r0, 8f                     @ a load is under way: the list stays
    str r5, [r4, #4]
    movs r0, #1
    strb r0, [r4, #3]               @ the preset list follows once it has loaded
    movs r1, #0
    b 3f
2:  mov r1, #-1
3:  movs r0, #0
    strb r0, [r4]
    mov r0, r6
    bl sl_presets
8:  pop {r4, r5, r6, pc}
9:  bx lr

sl_presets:                         @ r0 the preset list, r1 its highlighted preset (-1: the current one): back to presets
    push {r4, r5, r6, lr}
    sub sp, #8
    mov r4, r0
    str r1, [sp, #4]
    cmp r1, #0
    bge 1f
    movs r0, #0
    add r1, sp, #4
    movs r2, #0
    CALL GET_CUR_REF
1:  ldr r1, [sp, #4]                @ the stock's own place for it: rows 0..3 at the top, 122..125 at the bottom, else row 2
    cmp r1, #3
    bhi 2f
    mov r2, r1
    movs r3, #0
    b 4f
2:  cmp r1, #0x79
    bhi 3f
    movs r2, #2
    subs r3, r1, #2
    b 4f
3:  sub r2, r1, #0x7a
    movs r3, #0x7a
4:  str r1, [r4, #0x95c]
    strb r2, [r4, #0x958]
    strb r3, [r4, #0x959]
    mov r0, r4
    CALL POPULATE_STOCK
    movs r0, #PL_PANEL
    CALL PANEL_IS
    cbz r0, 5f
    mov r0, r4
    CALL LABELS_STOCK
5:  movs r0, #1
    movs r1, #1
    CALL REDRAW
    add sp, #8
    pop {r4, r5, r6, pc}

.thumb_func
sl_vtick:                           @ the preset list's tick listener (r1 view): the presets of a setlist chosen in the list
    adr.w r2, sl_ui
    ldrb r3, [r2, #3]
    cbz r3, 1f
    ldr r3, [r2, #4]
    ldr r0, =CUR
    ldr r0, [r0]
    cmp r0, r3
    bne 1f
    movs r0, #0
    strb r0, [r2, #3]
    push {r1, lr}
    mov r0, r1
    mov r1, #-1
    bl sl_presets
    pop {r1, lr}
1:  ldr ip, =VTICK_STOCK
    bx ip

.thumb_func
sl_action:                          @ the preset list panel's listener (r0 event): ACTION's release renames the setlist
    adr.w r2, sl_ui
    ldrb r3, [r2]
    cbnz r3, 1f
    ldr ip, =ACTION_STOCK
    bx ip
1:  ldr r3, [r0, #4]
    cmp r3, #2
    bne 9f
    ldrb r3, [r0, #1]
    cmp r3, #6
    beq sl_rename
9:  bx lr

sl_rename:                          @ the Save screen, mode 4, on the highlighted setlist's name
    push {r4, r5, r6, lr}
    sub sp, #8
    ldr r4, =SAVE_VIEW
    movs r0, #4
    strb r0, [r4, #0x24]
    adr.w r5, sl_ui
    ldrb r5, [r5, #1]
    strb r5, [r4, #0x28]
    adr.w r0, sl_title
    CALL STRLEN
    mov r2, r0
    adr.w r1, sl_title
    add r0, r4, #0x4c
    CALL TEXT_SET
    add r0, r4, #0x38
    movs r1, #0
    movs r2, #0x11
    CALL MEMSET
    mov r0, r5
    bl sl_name
    mov r1, r0
    add r0, r4, #0x38
    movs r2, #16
    CALL STRNCPY
    addw r0, r4, #0x624             @ the name the editor works on
    add r1, r4, #0x38
    movs r2, #16
    CALL MEMCPY
    movs r6, #0
1:  addw r3, r4, #0x624             @ each character's widget
    ldrb r3, [r3, r6]
    strb r3, [sp]
    movs r3, #0
    strb r3, [sp, #1]
    mov r0, sp
    CALL STRLEN
    mov r2, r0
    mov r1, sp
    movs r0, #0x30
    mla r0, r6, r0, r4
    adds r0, #0xa4
    CALL TEXT_SET
    adds r6, #1
    cmp r6, #16
    bne 1b
    movs r0, #4
    CALL SET_VIEW
    movs r0, #6
    CALL SET_PANEL
    add sp, #8
    pop {r4, r5, r6, pc}

.thumb_func
sl_save_ok:                         @ the Save screen's OK (r0 the screen, r3 its mode): mode 4 renames the setlist
    cmp r3, #4
    beq 1f
    cmp r3, #3
    bhi 2f
    ldr ip, =SAVE_OK_TABLE
    bx ip
2:  ldr ip, =SAVE_OK_NONE
    bx ip
1:  bl sl_commit
    ldr ip, =SAVE_OK_BACK
    bx ip

sl_commit:                          @ r0 the Save screen: its name, trailing spaces dropped, for setlist [+0x28]
    push {r4, r5, r6, lr}
    sub sp, #0x18
    mov r4, r0
    mov r0, sp
    addw r1, r4, #0x624
    movs r2, #16
    CALL MEMCPY
    movs r0, #0
    strb r0, [sp, #16]
    mov r1, sp
    movs r2, #16
1:  cbz r2, 2f
    subs r3, r2, #1
    ldrb r0, [r1, r3]
    cmp r0, #0x20
    bhi 2f
    movs r0, #0
    strb r0, [r1, r3]
    mov r2, r3
    b 1b
2:  ldrb r0, [r4, #0x28]
    mov r1, sp
    bl sl_set_name
    add sp, #0x18
    pop {r4, r5, r6, pc}

sl_set_name:                        @ r0 setlist, r1 name: setlist 1's in the stock record, the others' in their Globals file
    cbnz r0, 1f
    ldr ip, =RENAME_STOCK
    bx ip
1:  push {r4, r5, r6, lr}
    mov r4, r0
    mov r5, r1
    ldr r0, =CACHE_LOCK
    CALL MUTEX_LOCK
    adr.w r6, sl_names
    movs r0, #ENTRY
    mla r6, r4, r0, r6
    str r4, [r6]
    adds r0, r6, #4
    movs r1, #0
    movs r2, #ENTRY - 4
    CALL MEMSET
    adds r0, r6, #4
    mov r1, r5
    movs r2, #16
    CALL STRNCPY
    sub sp, #8
    ldr r0, =GLOBALS
    str r0, [sp]
    movs r0, #0x10
    str r0, [sp, #4]
    adr.w r0, sl_names
    movs r1, #SETLISTS
    movs r2, #0
    movs r3, #NAMES_FILE
    CALL WRITE_DIR
    add sp, #8
    ldr r0, =CACHE_LOCK
    CALL MUTEX_UNLOCK
    pop {r4, r5, r6, pc}

@ ---- the Save screen's setlist: the Upper Knob's press picks the setlist the preset is saved into ----

.thumb_func
sl_save_enter:                      @ for the Save screen's enter, its call of GET_CUR_REF: the setlist starts as the current one
    push {r4, lr}
    adr.w r4, sl_dest
    movs r3, #0
    str r3, [r4]
    CALL GET_CUR_REF
    pop {r4, pc}

.thumb_func
sl_name_dest:                       @ for the Save screen's calls of the preset name getter (0, preset, default)
    DEST r0
    ldr ip, =NAME_GET
    bx ip

.thumb_func
sl_save_dest:                       @ for the Save screen's tail call of the preset save (0, preset, name)
    DEST r0
    ldr ip, =SAVE_PRESET
    bx ip

.thumb_func
sl_load_exact:                      @ for the save's load of the preset it saved (setlist, preset): that setlist, as HX Edit's
    b sl_explicit

.thumb_func
sl_dname:                           @ for the Save screen's text of the name at its location (text): "S2 " before it
    EN r1
    beq 9f
    push {r4, lr}
    mov r1, r0
    adr.w r4, sl_locbuf
    DEST r2
    adds r2, #'1'
    movs r3, #'S'
    strb r3, [r4]
    strb r2, [r4, #1]
    movs r3, #' '
    strb r3, [r4, #2]
    adds r0, r4, #3
    movs r2, #20
    CALL STRNCPY
    movs r0, #0
    strb r0, [r4, #23]
    mov r0, r4
    pop.w {r4, lr}
9:  ldr ip, =NAME_SET
    bx ip

.thumb_func
sl_save_key:                        @ the Save screen's key listener (r0 event, r1 its state): the Upper Knob's press, next setlist
    ldr r2, [r0, #4]
    cmp r2, #1
    bne 9f
    ldrb r2, [r0, #1]
    cmp r2, #3
    bne 9f
    ldrb r2, [r1, #0xa]
    cbnz r2, 9f
    ldr r2, [r1]
    ldrb r2, [r2, #0x24]
    cbnz r2, 9f
    EN r2
    beq 9f
    push {r4, lr}
    mov r4, r1
    DEST r0
    adds r0, #1
    and r0, r0, #(SETLISTS - 1)
    adds r0, #1
    adr.w r1, sl_dest
    str r0, [r1]
    ldr r1, [r4, #0x14]
    ldr r2, =NEW_PRESET
    movs r0, #0
    bl sl_name_dest
    bl sl_dname
    movs r0, #0
    movs r1, #1
    pop.w {r4, lr}
    ldr ip, =REDRAW
    bx ip
9:  ldr ip, =SAVE_KEY_STOCK
    bx ip

@ ---- USB: HX Edit's editor service gets command CMD (tools/usb_commands.py), the eight setlist names ----
@ Request params nil or a map without key 0x6d: read. {0x6b: setlist 0..7, 0x6d: name}: rename that setlist (16 characters kept;
@ "" clears it), then read. The reply's result is an array of 8 str, setlist 1's from the stock record, an unnamed setlist's "".

sl_usb_register:                    @ after the editor registers its commands at boot: CMD too
    push {r4, lr}
    sub sp, #16
    adr.w r0, sl_usb_cmd
    orr r0, r0, #1
    ldr r1, =USB_NO_PARAMS
    movs r2, #0
    str r0, [sp, #4]
    str r1, [sp, #8]
    str r2, [sp, #12]
    movs r0, #CMD
    add r1, sp, #4
    CALL USB_REGISTER
    add sp, #16
    pop {r4, pc}

sl_usb_cmd:                         @ r0 the editor's stream, r1 the request {+0 bytes, +4 count, +8 the params' offset, +0xc seq}
    push {r4-r11, lr}
    sub sp, #28                     @ [sp] the reply's bytes, [sp, #4] the name, 17 bytes
    mov r4, r0
    mov r5, r1
    ldr r6, [r5]
    ldr r7, [r5, #4]
    add r7, r6                      @ the end
    ldr r0, [r5, #8]
    add r6, r0                      @ the params
    mvn r8, #0                      @ the setlist: none
    movs r9, #0                     @ the name
    movs r10, #0                    @ its bytes
    cmp r6, r7
    bhs 8f                          @ no params: read
    ldrb r0, [r6], #1
    cmp r0, #0xc0
    beq 8f                          @ nil: read
    and r1, r0, #0xf0
    cmp r1, #0x80
    bne 9f
    and r11, r0, #0xf               @ the map's entries
1:  cmp r11, #0
    beq 7f
    cmp r6, r7
    bhs 9f
    ldrb r3, [r6], #1               @ a key: a positive fixint
    cmp r3, #0x80
    bhs 9f
    cmp r6, r7
    bhs 9f
    ldrb r0, [r6], #1
    cmp r0, #0x80
    blo 4f                          @ a positive fixint
    cmp r0, #0xcc
    bne 2f
    cmp r6, r7
    bhs 9f
    ldrb r0, [r6], #1               @ a uint8
    b 4f
2:  and r1, r0, #0xe0
    cmp r1, #0xa0
    bne 3f
    and r1, r0, #0x1f               @ a fixstr
    b 5f
3:  cmp r0, #0xd9                   @ a str8
    it ne
    cmpne r0, #0xc4                 @ or a bin8
    bne 9f
    cmp r6, r7
    bhs 9f
    ldrb r1, [r6], #1
    b 5f
4:  cmp r3, #0x6b
    it eq
    moveq r8, r0
    b 6f
5:  add r2, r6, r1
    cmp r2, r7
    bhi 9f
    cmp r3, #0x6d
    itt eq
    moveq r9, r6
    moveq r10, r1
    mov r6, r2
6:  sub r11, r11, #1
    b 1b
7:  cmp r9, #0
    beq 8f                          @ no name: read
    cmp r8, #SETLISTS
    bhs 9f                          @ no setlist, or not 0..7
    cmp r10, #16
    it hi
    movhi r10, #16
    add r0, sp, #4
    mov r1, r9
    mov r2, r10
    CALL MEMCPY
    add r0, sp, #4
    movs r1, #0
    strb r1, [r0, r10]
    mov r0, r8
    add r1, sp, #4
    bl sl_set_name
8:  bl sl_names_pack
    str r0, [sp]
    mov r0, r4
    ldrh r1, [r5, #0xc]
    movs r2, #0
    adr.w r3, sl_usbbuf
    CALL USB_REPLY
    b 0f
9:  mvn r0, #2                      @ USB_BAD
0:  add sp, #28
    pop {r4-r11, pc}

sl_names_pack:                      @ -> r0 the bytes of sl_usbbuf: a MessagePack array of the eight names, str8 each
    push {r4-r7, lr}
    sub sp, #4
    ldr r0, =CACHE_LOCK
    CALL MUTEX_LOCK
    adr.w r4, sl_usbbuf
    movs r0, #0x98                  @ fixarray, 8
    strb r0, [r4], #1
    movs r5, #0
1:  cbnz r5, 2f
    ldr r6, =STOCK_NAME
    b 3f
2:  adr.w r6, sl_names
    movs r0, #ENTRY
    mla r6, r5, r0, r6
    adds r6, #4
3:  movs r7, #0                     @ its bytes, at most ENTRY - 4
4:  cmp r7, #ENTRY - 4
    beq 5f
    ldrb r0, [r6, r7]
    cbz r0, 5f
    adds r7, #1
    b 4b
5:  movs r0, #0xd9
    strb r0, [r4], #1
    strb r7, [r4], #1
    mov r0, r4
    mov r1, r6
    mov r2, r7
    CALL MEMCPY
    add r4, r7
    adds r5, #1
    cmp r5, #SETLISTS
    bne 1b
    ldr r0, =CACHE_LOCK
    CALL MUTEX_UNLOCK
    adr.w r0, sl_usbbuf
    subs r0, r4, r0
    add sp, #4
    pop {r4-r7, pc}

.thumb_func
sl_top:                             @ after the top view's paint (r0 framebuffer): a sheet with setlist n's digit beside the preset number, its
                                    @ bottom level with the preset number's, at sl_where's x
    push {r4-r8, lr}                @ drawn into the framebuffer, which the next paint's copy keeps, so redrawn after every paint
    sub sp, #24
    mov r4, r0
    bl sl_where
    mov r8, r0
    adr.w r7, sl_tag
    CALL WLOCK
    ldr r5, =PNUM
    ldrb r6, [r5, #0x2a]            @ the number visible: the tag shown, while On
    EN r0
    it eq
    moveq r6, #0
    mov.w r0, #-1                   @ the place the tick follows: none while the number or Setlists hides the tag
    cmp r6, #0
    it ne
    movne r0, r8
    str r0, [r7, #16]
    cmp r8, #0
    it eq
    moveq r6, #0
    ldr r0, [r7]
    cbz r0, 2f
    ldr r1, [r7, #12]
    cbz r6, 1f
    cmp r1, r8
    beq 2f
1:  cmp r1, #TAG_LEFT_X             @ hidden or moved: erase where it was
    itt eq
    moveq r0, #1
    streq r0, [r7, #20]             @ that erase may cut BPM Display's tempo, which only a Home paint redraws
    ldr r2, [r7, #4]
    movs r0, #0
    movs r3, #TAG_W
    mov ip, #TAG_H
    bl sl_box
2:  str r6, [r7]
    cmp r6, #0
    beq 3f
    str r8, [r7, #12]
    ldr r2, [r5, #0xc]              @ the number's bottom: its top less its height (hx35_boldFont inks from its cell's row 0)
    ldr r0, [r5, #0x14]
    subs r2, r2, r0
    str r2, [r7, #4]
    movs r0, #0
    mov r1, r8
    movs r3, #TAG_W
    mov ip, #TAG_H
    bl sl_box
    ldr r5, [r7, #4]                @ the sheet's bottom
    ldr r0, =GREY                   @ the sheet: grey, then black inside its edge
    mov r1, r8
    mov r2, r5
    movs r3, #TAG_W
    mov ip, #TAG_H
    bl sl_box
    movs r0, #0
    add.w r1, r8, #1
    adds r2, r5, #1
    movs r3, #TAG_W - 2
    mov ip, #TAG_H - 2
    bl sl_box
    movs r6, #0                     @ the fold, row k from the top: black right of its diagonal, grey on it
4:  adds r2, r5, #TAG_H - 1
    subs r2, r2, r6
    add.w r1, r8, r6
    adds r1, #TAG_FOLD_DX
    push {r1, r2}
    ldr r0, =GREY
    movs r3, #1
    mov ip, #1
    bl sl_box
    pop {r1, r2}
    adds r1, #1
    rsb r3, r6, #TAG_FOLD - 1
    cbz r3, 5f
    movs r0, #0
    mov ip, #1
    bl sl_box
5:  adds r6, #1
    cmp r6, #TAG_FOLD
    blo 4b
    ldr r0, =GREY                   @ the folded flap's edges: down from the top, then across to the right edge
    add.w r1, r8, #TAG_FOLD_DX
    add.w r2, r5, #TAG_H - TAG_FOLD
    movs r3, #1
    mov ip, #TAG_FOLD
    bl sl_box
    ldr r0, =GREY
    add.w r1, r8, #TAG_FOLD_DX
    add.w r2, r5, #TAG_H - TAG_FOLD
    movs r3, #TAG_FOLD
    mov ip, #1
    bl sl_box
    ldr r0, =CUR                    @ the digit, centred, its ink rows 7..27 of the sheet
    ldr r0, [r0]
    adds r0, #'1'
    strb r0, [r7, #8]
    movs r1, #TAG_FONT
    str r1, [sp, #4]
    ldr r1, =WHITE
    str r1, [sp, #8]
    movs r1, #0                     @ anchor 0: x the left edge, y the bottom
    str r1, [sp, #12]
    movs r1, #1
    str r1, [sp, #16]
    cmp r0, #'1'
    ite eq
    moveq r3, #(TAG_W - 8) / 2
    movne r3, #(TAG_W - 14) / 2
    add r3, r8
    adds r5, #2                     @ the cell's bottom: ink from its row 5, the digit's from the sheet's row 7
    str r5, [sp]
    movs r2, #1
    add.w r1, r7, #8
    mov r0, r4
    CALL DRAW_TEXT
3:  CALL WUNLOCK
    add sp, #24
    pop {r4-r8, pc}

.thumb_func
sl_where:                           @ -> r0 the sheet's x, or 0 for none
.if SL_BPM
    push {r4, lr}
    movs r0, #SETTING_BPM_DOT
    movs r1, #SETTING_BPM_DOT_MAX
    movs r2, #SETTING_BPM_DOT_DEFAULT
    bl hxtra_setting_get
    cmp r0, #SL_DOT_RIGHT           @ Both keeps TAG_X, under its right dot: this branch goes when Both is removed
    bne 8f
    movs r0, #SETTING_BPM_FONT
    movs r1, #SETTING_BPM_FONT_MAX
    movs r2, #SETTING_BPM_FONT_DEFAULT
    bl hxtra_setting_get
    movs r4, #1
    lsls r4, r0
    tst r4, #SL_FONTS_LEFT
    bne 7f
    tst r4, #SL_FONTS_LEFT_NO_X
    beq 9f
    CALL SL_EXTERNAL                @ the stock flag BPM Display adds " X" for, which reaches TAG_LEFT_X in these sizes
    cbnz r0, 9f
7:  movs r0, #TAG_LEFT_X
    pop {r4, pc}
8:  movs r0, #TAG_X
    pop {r4, pc}
9:  movs r0, #0
    pop {r4, pc}
.else
    movs r0, #TAG_X
    bx lr
.endif

.thumb_func
sl_follow:                          @ the tick: the repaints sl_top cannot ask for from inside a paint
    push {r4, lr}
    adr.w r4, sl_tag
    ldr r0, [r4, #20]
    cbz r0, 1f
    movs r0, #0
    str r0, [r4, #20]
    movs r1, #1                     @ list A alone: BPM Display redraws its tempo over the erased sheet
    CALL REDRAW
1:  ldr r0, [r4, #16]
    adds r0, #1
    beq 9f
    bl sl_where
    ldr r1, [r4, #16]
    cmp r0, r1
    beq 9f
    str r0, [r4, #16]               @ asked once: off Home, the paint that brings Home back places it anyway
    movs r0, #1                     @ " X" comes and goes with no top view paint; list A paints first, so the tempo is drawn before
    movs r1, #1                     @ the sheet goes over it or erases it
    CALL REDRAW
9:  pop {r4, pc}

sl_box:                             @ (r4 framebuffer, r0 colour, r1 x, r2 y, r3 w, ip h): a filled box, from its bottom left
    push {r4, lr}
    sub sp, #16
    str ip, [sp]
    str r0, [sp, #4]
    mov r0, r4
    movs r4, #0                     @ anchor 0: x, y the bottom left
    str r4, [sp, #8]
    CALL FILL
    add sp, #16
    pop {r4, pc}

HXTRA_SETTING_GET
HXTRA_SETTING_SET
.ltorg
.balign 4
sl_data:
    .word 0                         @ ms since the LED task started, held at SL_WAIT .. SL_WAIT + SL_EVERY
    .word 0xff                      @ the setting value last followed (0xff: none yet, so the saved one is followed at boot)
    .word 0                         @ an explicit choice + 1, for the tick to store
    .word 0                         @ 1 while Setlists is On: the tick's copy of the setting
    .word 0                         @ 1 once setlists 2..8 are made (sl_create), this boot
    .word 0                         @ CC 32's setlist + 1, for the next Program Change
.balign 4
sl_ui:
    .byte 0                         @ 1 while the preset list is the setlist list
    .byte 0                         @ the highlighted setlist
    .byte 0                         @ the setlist on the top row
    .byte 0                         @ 1 until the setlist chosen in the list has loaded
    .word 0                         @ that setlist
.balign 4
sl_hidden:                          @ the preset list's knob widgets the setlist list hides: images, then texts
    .hword 0x624, 0x670, 0x6bc, 0x708, 0x754, 0
    .hword 0x7a0, 0x7f8, 0x8a8, 0x900, 0
.balign 4
sl_numbers:
    .asciz "1"
    .asciz "2"
    .asciz "3"
    .asciz "4"
    .asciz "5"
    .asciz "6"
    .asciz "7"
    .asciz "8"
.balign 4
sl_default:
    .asciz "Setlist 1"
.balign 4
sl_hint:
    .asciz "ACTION: Rename"
.balign 4
sl_title:
    .asciz "Rename Setlist"
.balign 4
sl_tag:                             @ the setlist sheet: 1 while shown, its bottom, its digit, its x, sl_where's last place (-1: none), a Home paint owed
    .word 0, 0
    .ascii "1"
    .byte 0, 0, 0
    .word TAG_X, -1, 0
.balign 4
sl_dest:
    .word 0                         @ the Save screen's setlist + 1; 0: the current one
.balign 4
sl_locbuf:
    .space 24
.balign 4
sl_names:                           @ setlist N's entry at N; 0 is unused (setlist 1's name is the stock one); one spare
    .space ENTRY * (SETLISTS + 1)
sl_rbuf:
    .space 0x200
.balign 4
sl_usbbuf:                          @ the names' reply: 1 + 8 x (2 + 32) bytes at most
    .space 0x114
