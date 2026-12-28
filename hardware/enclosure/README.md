# Frame for the PCB

Two printed rings hold the board by its edge. The centre stays open on both sides, and no metal touches the table.

**Not printed yet.** The fit was checked against the 3D model of the board only.

![Frame around the board](../../docs/img/frame.jpg)

| | |
|---|---|
| Print | [lower ring](https://github.com/borelg/AmpereHunter/raw/master/hardware/enclosure/ampere_hunter_frame_bottom.stl), [upper ring](https://github.com/borelg/AmpereHunter/raw/master/hardware/enclosure/ampere_hunter_frame_top.stl) (STL, in printing position) |
| Edit | STEP files in this folder, or `enclosure.py` |
| Size | 81 × 55 × 15 mm |
| Screws | four M3 × 10 mm with a head of up to 6 mm. They cut their own thread, without nuts |
| Material | PETG or ABS. Do not use carbon-filled filament: it can conduct |
| Settings | 0.2 mm layers, 4 walls, no supports |

![The two rings, the board and the screws](../../docs/img/frame-parts.jpg)

**Do not drill the board.** Its 2.7 mm holes only take the plastic pins of the lower ring. The screws sit outside the board.

Print the lower ring first and try one screw. If it is too tight or too loose, change `TAP` in `enclosure.py`.
