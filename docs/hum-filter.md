# Hum Filter

Hum Filter is an optional mono EQ block on HX Stomp and HX Stomp XL.
Select **Hum Filter block** on the setup page or build with `HX_HUM_FILTER=1`.
Find the block under **EQ › Hum Filter**.

**Verified offline only.** The block has not been tested on either device. Installation, DSP timing, preset and snapshot behavior, and HX Edit compatibility still need hardware checks.

**The learned profile is not saved.** It belongs to the live block instance, not to a preset or snapshot.
Relearn after loading a preset, replacing the block, or restarting the unit.
Changing **Mains** discards the profile and cancels a capture in progress.

## Learn the hum

1. Add and enable the block on a mono path. Put it before heavy gain, compression, or a gate that could hide the hum.
2. Set **Mains** to **50 Hz** or **60 Hz** for your power supply.
3. Mute the strings without turning down the guitar volume. Set **Learn** to **Off**, then **On**.
4. Keep the block enabled and the strings muted for four seconds. Audio passes through unchanged during capture.
5. Set **Amount** high and compare with **Amount** at zero while the strings stay muted. A valid capture reduces hum. A rejected capture leaves audio unchanged at every **Amount** setting. The unit does not show a separate capture status.

The block stops learning on its own after four seconds. Leaving **Learn** on does not restart it.
For a new capture, turn **Learn** off and back on. The new capture discards the previous profile, even if the new capture is rejected.
**Amount** at zero always passes audio through unchanged.

## What the block filters

The block measures energy at the selected mains frequency and its second and third harmonics. A band qualifies only if it contains enough absolute energy and more than 5% of the input power in both two-second halves. Silence and hum below the detection threshold leave the block dry.

The accepted bands stay fixed while you play. Each band uses a notch about 3 Hz wide at full **Amount**. The block does not estimate mains frequency or track drift. Suppression falls off as the hum moves away from the selected frequency. It is not a crackle remover.

A played note or overtone at a learned harmonic is indistinguishable from hum to the filter and attenuates too. Notes close to the notch can also lose level. Reduce **Amount** if the effect on a note is too strong.
