# Third-party notices

VIZ is MIT licensed (see `LICENSE`). It also contains the following third-party work.

## GNU Unifont

- File: `lib/assets/unifont_jp.otf` (Unifont-JP 15.1.01), unmodified
- Copyright © 1998-2023 Roman Czyborra, Paul Hardy, Qianqian Fang, Andrew Miller, Johnnie Weaver, David Corbett, Nils Moskopp, Rebecca Bettencourt, Minseo Lee, Ho-Seok Ee, et al.
- Source: https://unifoundry.com/unifont/
- Licence: dual-licensed under the SIL Open Font License 1.1 and the GNU GPL version 2 or later with the GNU Font Embedding Exception. VIZ distributes it under the SIL Open Font License 1.1, see `LICENSES/OFL-1.1.txt`.

## play.core

- Copyright Andreas Gysin (ertdfgcvb)
- Source: https://github.com/ertdfgcvb/play.core (v1.1)
- Licence: Apache License 2.0, see `LICENSES/Apache-2.0.txt`
- Changes: ported from JavaScript to Python and modified. These files contain ported or derived parts:
  - `procedural/core/mathx.py`: number helpers
  - `procedural/core/sdf.py`: smooth boolean functions and segment distance, which play.core credits to Inigo Quilez
  - `procedural/core/noise.py`: `ValueNoise`
  - `procedural/effects/flame.py`, `procedural/effects/plasma.py`, `procedural/effects/moire.py`: parts of the core formulas
  - `lib/box_chars.py`: the `plasma` gradient string
