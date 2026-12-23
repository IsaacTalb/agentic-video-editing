# Transition sound for vertical edits

Make original mono 48 kHz WAVs locally with Python, without a key, network, samples, or editor launch:

```powershell
.\studio.cmd sfx list --json
.\studio.cmd sfx pack --out-dir ".\local-transition-pack"
.\studio.cmd sfx generate --preset air-swish --out-dir ".\single-sound"
```

The pack includes 12 WAV files and `sfx-manifest.json`. Use a new directory; files are never replaced. These are original procedural sounds made with seeded oscillators and noise. Keep the manifest with your local pack and generated audio out of Git.

In addition to the four transitions below, use **slice** for a blade sweep, **broken** for a crack, **pieces** for scattering fragments, and **happy**, **sad**, **enjoy**, **excite** or **wonder** for musical accents. Use the exact lowercase names in [motion shots](MOTION.md).

| Sound | Length | Placement | Best for |
| --- | --- | --- | --- |
| soft-click | 0.16 s | Start ~6 ms before the reveal | UI tap or a key word popping in |
| air-swish | 0.48 s | Start 250 ms before the cut | Fast camera move or object crossing frame |
| low-impact | 0.70 s | Start ~12 ms before the hit | Beat drop, answer reveal, final logo |
| short-riser | 1.60 s | Start 1.50 s before the reveal | Building tension into a payoff |

Set the clip start to **cut time minus the manifest anchor**. For example, an air swish aligned to a cut at 5.00 s starts at 4.75 s. In a frame-based editor, snap to the nearest frame and audition around the cut. If the calculated start is before frame zero, choose a shorter sound rather than pushing the payoff late.

In the Studio Media tab, open **Sound Browser**, upload the WAV files, and audition before placing them. OpenClaw can use `studio.cmd media import --type sfx --file PATH --json` only for folders already allowed by the owner in [import-roots.json](API.md). Generating the pack never uploads, imports, or starts Studio.

Mix voice first. These files peak at about −8 dBFS before track gain; as a starting point under speech, lower the SFX another 12–18 dB. Put heavy hits between words, not over consonants. Use one sound per important beat rather than stacking a riser, swish, and hit on every cut. On phone speakers check that the first line stays clear, then listen through on headphones for abrupt tails and clipping. Leave quiet gaps on purpose.
