# Hum Filter

**Verified offline.** The [Hum Filter](../../hum-filter.md) is a new mono block on HX Stomp and HX Stomp XL. `tools/patch_hum_filter.py` uses `fx_block.add_block` to register preset ID 383. It selects an unused primitive against the built image, so the primitive can vary with the other installed blocks. The preset ID does not change.

When Hum Filter follows Hold Sustain, MIDI, or Phones, those steps leave the active Entry 3 tables at the tail. Hum Filter extends the tables there and moves them home. An extra copy for each block exceeded the Entry 3 partition with all Stomp web options selected.

The profile is a mask of the selected mains fundamental and its second and third harmonics. The 48 kHz kernel takes 12,000 calls of 16 samples to learn. It averages each 16-sample input for the 3 kHz detector but measures reference power before averaging. A band needs approximately −88 dBFS RMS and 5% of the input power in each half. No valid bands leaves the block dry.

The playback path subtracts the bandpass output of a state-variable filter at each accepted harmonic. At full Amount, the nominal half-power bandwidth of each notch is 3 Hz. The profile does not change as you play. This avoids continuous adaptive cancellation and does not attempt to identify a guitar component at the same frequency. The profile, detector sums, and history fit in the mono host's normal instance memory. Only coefficients are shared.

`tests/test_hum_filter_kernel.py` assembles and runs the SHARC kernel in `ssim`. With the fundamental 0.1 Hz off center, it checks that the learned bands stay below 20% of their input amplitude. It also checks a harmonic withheld from capture and the levels of E2 and B2. `tests/test_hum_filter_firmware.py` builds and inspects each unit's stock image with and without NAM and Metronome. It follows the mono graph to the selected primitive and checks the loaded instructions against the assembled kernel. `tests/test_block3.py` checks the 420-word Block 3 allocation and 1,748-byte Entry 2 increase.

No hardware run has been performed. Installation, DSP load on a unit, and HX Edit compatibility are unverified.
