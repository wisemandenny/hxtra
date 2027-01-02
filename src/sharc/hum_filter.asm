// Mono effect host: I0 instance, I1 input, I2 output, 16 samples at 48 kHz.
// Mutable data is entirely in the stock zero-initialized 145-word instance.
.equ MAINS,       5
.equ AMOUNT,      6
.equ LEARN,       7
.equ SEEN,       20
.equ LAST_LEARN, 21
.equ LAST_MAINS, 22
.equ LEFT,       23
.equ FIRST,      24
.equ PROFILE,    25
.equ RESULT,     26
.equ TOTAL,      27
.equ BANDS,      28                 // 3 x (integrator 1, integrator 2, capture energy)
.equ SAVE,       40
.equ HALF_CALLS, 6000
.equ CALLS,      12000
.equ IDLE,       0
.equ LEARNING,   1
.equ READY,      2
.equ NO_HUM,     3                  // idle, with the last capture explicitly rejected
.equ INV_BLOCK,  0x3d800000
.equ MIN_POWER,  0x3727c5ac         // power sum equivalent to -88 dBFS RMS over 6000 blocks
.equ FRACTION,   0x3d4ccccd         // at least 5% of the input power, in each half
.equ PEYEN,      0x200000
.equ BDCST9,     0x400000

.section dm HUM_DM_BASE
HUM_50: .word HUM_COEFFS_50
HUM_60: .word HUM_COEFFS_60

.section pm KIT_PM_BASE
CUSTOM_AMP_ENTRY:
    DM(SAVE, I0) = MODE1;
    BIT CLR MODE1 PEYEN | BDCST9;
    NOP;
    DM(SAVE + 1, I0) = R0;
    DM(SAVE + 2, I0) = R1;
    DM(SAVE + 3, I0) = R2;
    DM(SAVE + 4, I0) = R3;
    DM(SAVE + 5, I0) = R4;
    DM(SAVE + 6, I0) = R5;
    DM(SAVE + 7, I0) = R6;
    DM(SAVE + 8, I0) = R7;
    DM(SAVE + 9, I0) = R8;
    DM(SAVE + 10, I0) = R9;
    DM(SAVE + 11, I0) = R10;
    DM(SAVE + 12, I0) = R11;
    DM(SAVE + 13, I0) = R12;
    DM(SAVE + 14, I0) = R13;
    DM(SAVE + 15, I0) = R14;
    DM(SAVE + 16, I0) = R15;
    R0 = I4;
    DM(SAVE + 17, I0) = R0;
    R0 = I5;
    DM(SAVE + 18, I0) = R0;
    R0 = I6;
    DM(SAVE + 19, I0) = R0;
    R0 = I7;
    DM(SAVE + 20, I0) = R0;
    R0 = L4;
    DM(SAVE + 21, I0) = R0;
    R0 = L5;
    DM(SAVE + 22, I0) = R0;
    R0 = L6;
    DM(SAVE + 23, I0) = R0;
    R0 = L7;
    DM(SAVE + 24, I0) = R0;
    L4 = 0;
    L5 = 0;
    L6 = 0;
    L7 = 0;
    R15 = I0;
    R14 = BANDS;
    R14 = R14 + R15;
    R0 = DM(MAINS, I0);
    R0 = PASS R0;
    I7 = HUM_50;
    IF EQ JUMP hum_read_learn;
    I7 = HUM_60;
hum_read_learn:
    R1 = DM(LEARN, I0);
    R2 = DM(SEEN, I0);
    R2 = PASS R2;
    IF NE JUMP hum_knobs;
    DM(LAST_LEARN, I0) = R1;         // never learn just because a preset loaded with Learn on
    DM(LAST_MAINS, I0) = R0;
    R2 = 1;
    DM(SEEN, I0) = R2;
hum_knobs:
    R2 = DM(LAST_MAINS, I0);
    DM(LAST_MAINS, I0) = R0;
    R3 = DM(LAST_LEARN, I0);
    DM(LAST_LEARN, I0) = R1;
    COMP(R0, R2);
    IF EQ JUMP hum_edge;
    R0 = IDLE;
    DM(RESULT, I0) = R0;
    DM(LEFT, I0) = R0;
    DM(PROFILE, I0) = R0;
hum_edge:
    R1 = PASS R1;
    IF EQ JUMP hum_copy;
    R3 = PASS R3;
    IF NE JUMP hum_copy;
    R0 = LEARNING;
    DM(RESULT, I0) = R0;
    R0 = CALLS;
    DM(LEFT, I0) = R0;
    R0 = 0;
    DM(PROFILE, I0) = R0;
    CALL hum_clear;

hum_copy:
    I4 = I1;
    I5 = I2;
    R0 = DM(LEFT, I0);
    R0 = PASS R0;
    IF NE JUMP hum_collect;
    LCNTR = 16, DO hum_dry UNTIL LCE;
      R0 = DM(I4, 1);
hum_dry: DM(I5, 1) = R0;
    R12 = DM(PROFILE, I0);
    R12 = PASS R12;
    IF EQ JUMP hum_out;
    R13 = DM(AMOUNT, I0);
    MODIFY(I7, 12);
    I6 = R14;
hum_apply_band:
    BTST R12 BY 0;
    IF NOT SZ JUMP hum_apply;
    MODIFY(I6, 3);
    MODIFY(I7, 4);
    JUMP hum_apply_next;
hum_apply:
    I5 = I2;
    F4 = DM(I7, 1);
    F5 = DM(I7, 1);
    F6 = DM(I7, 1);
    F7 = DM(I7, 1);
    F7 = F7 * F13;
    F1 = DM(0, I6);
    F2 = DM(1, I6);
    LCNTR = 16, DO hum_sample UNTIL LCE;
      R0 = DM(0, I5);
      // Topology-preserving state-variable bandpass, with unity response at its center.
      F3 = F0 - F2;
      F8 = F4 * F1;
      F9 = F5 * F3;
      F8 = F8 + F9;
      F9 = F5 * F1;
      F10 = F6 * F3;
      F9 = F9 + F10;
      F1 = F8 - F1;
      F1 = F1 + F8;
      F9 = F9 + F9;
      F2 = F2 + F9;
      F10 = F7 * F8;
      F11 = F0 - F10;
      // Preserve the original word, including signed zero, at Amount 0.
      R13 = PASS R13;
      IF NE R0 = R11;
hum_sample: DM(I5, 1) = R0;
    DM(I6, 1) = F1;
    DM(I6, 1) = F2;
    MODIFY(I6, 1);
hum_apply_next:
    R12 = LSHIFT R12 BY -1;
    IF NOT SZ JUMP hum_apply_band;
    JUMP hum_out;

hum_collect:
    R1 = 0;
    R2 = 0;
    LCNTR = 16, DO hum_measure UNTIL LCE;
      R0 = DM(I4, 1);
      DM(I5, 1) = R0;
      F1 = F1 + F0;
      F0 = F0 * F0;
hum_measure: F2 = F2 + F0;
    R3 = INV_BLOCK;
    F0 = F1 * F3;
    F2 = F2 * F3;
    F1 = DM(TOTAL, I0);
    F2 = F2 + F1;
    DM(TOTAL, I0) = F2;
    I6 = R14;
    LCNTR = 3, DO hum_energy UNTIL LCE;
      F4 = DM(I7, 1);
      F5 = DM(I7, 1);
      F6 = DM(I7, 1);
      F7 = DM(I7, 1);
      F1 = DM(0, I6);
      F2 = DM(1, I6);
      F3 = F0 - F2;
      F8 = F4 * F1;
      F9 = F5 * F3;
      F8 = F8 + F9;
      F9 = F5 * F1;
      F10 = F6 * F3;
      F9 = F9 + F10;
      F1 = F8 - F1;
      F1 = F1 + F8;
      F9 = F9 + F9;
      F2 = F2 + F9;
      F10 = F7 * F8;
      F10 = F10 * F10;
      DM(I6, 1) = F1;
      DM(I6, 1) = F2;
      F11 = DM(0, I6);
      F11 = F11 + F10;
hum_energy: DM(I6, 1) = F11;
    R0 = DM(LEFT, I0);
    R0 = R0 - 1;
    DM(LEFT, I0) = R0;
    IF EQ JUMP hum_finish;
    R1 = HALF_CALLS;
    COMP(R0, R1);
    IF NE JUMP hum_out;
    CALL hum_mask;
    DM(FIRST, I0) = R0;
    // Keep the capture filters warm across the midpoint, but start new energy sums.
    R0 = 0;
    DM(TOTAL, I0) = R0;
    DM(BANDS + 2, I0) = R0;
    DM(BANDS + 5, I0) = R0;
    DM(BANDS + 8, I0) = R0;
    JUMP hum_out;
hum_finish:
    CALL hum_mask;
    R1 = DM(FIRST, I0);
    R0 = R0 AND R1;
    DM(PROFILE, I0) = R0;
    R1 = NO_HUM;
    IF EQ JUMP hum_result;
    R1 = READY;
hum_result:
    DM(RESULT, I0) = R1;
    CALL hum_clear;
    JUMP hum_out;

hum_mask:
    F0 = DM(TOTAL, I0);
    R1 = FRACTION;
    F0 = F0 * F1;
    R2 = MIN_POWER;
    F4 = MAX(F0, F2);
    R0 = 0;
    R1 = 1;
    I6 = R14;
    MODIFY(I6, 2);
    LCNTR = 3, DO hum_compare UNTIL LCE;
      F3 = DM(I6, 3);
      COMP(F3, F4);
      IF GT R0 = R0 OR R1;
hum_compare: R1 = LSHIFT R1 BY 1;
    RTS (LR);

hum_clear:
    I6 = R14;
    R0 = 0;
    DM(TOTAL, I0) = R0;
    LCNTR = 9, DO hum_zero UNTIL LCE;
hum_zero: DM(I6, 1) = R0;
    RTS (LR);

hum_out:
    R0 = DM(SAVE + 17, I0);
    I4 = R0;
    R0 = DM(SAVE + 18, I0);
    I5 = R0;
    R0 = DM(SAVE + 19, I0);
    I6 = R0;
    R0 = DM(SAVE + 20, I0);
    I7 = R0;
    R0 = DM(SAVE + 21, I0);
    L4 = R0;
    R0 = DM(SAVE + 22, I0);
    L5 = R0;
    R0 = DM(SAVE + 23, I0);
    L6 = R0;
    R0 = DM(SAVE + 24, I0);
    L7 = R0;
    R15 = DM(SAVE + 16, I0);
    R14 = DM(SAVE + 15, I0);
    R13 = DM(SAVE + 14, I0);
    R12 = DM(SAVE + 13, I0);
    R11 = DM(SAVE + 12, I0);
    R10 = DM(SAVE + 11, I0);
    R9 = DM(SAVE + 10, I0);
    R8 = DM(SAVE + 9, I0);
    R7 = DM(SAVE + 8, I0);
    R6 = DM(SAVE + 7, I0);
    R5 = DM(SAVE + 6, I0);
    R4 = DM(SAVE + 5, I0);
    R3 = DM(SAVE + 4, I0);
    R2 = DM(SAVE + 3, I0);
    R1 = DM(SAVE + 2, I0);
    R0 = DM(SAVE + 1, I0);
    MODE1 = DM(SAVE, I0);
    NOP;
    RTS (LR);
