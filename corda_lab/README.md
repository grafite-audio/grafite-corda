# Corda Lab

For a dedicated daemon and browser keyboard see [Performance](../docs/C13.md).
The following commands run the standalone editor and Web Audio preview.

Use Python 3 with NumPy and a browser with Web Audio. Run these commands
from the repository root in an environment with NumPy installed.

```sh
python3 corda_lab/corda_app.py --engine 3
python3 corda_lab/corda_app.py --engine 2 --port 8766 --no-browser
```

Run the second command in another terminal for comparison. Open the URL
printed by each server. The default port is 8765. If occupied, the server
tries a free port. Press Ctrl+C in the terminal to stop it. Reload the
page after upgrading the lab so the browser uses the current API.

The Factory menu includes Close Unison and Damped Board variants of
Grand Piano, Concert Grand and Warm Grand. Both reduce string detuning.
Damped Board also reduces modal Q. See [C9](../docs/C9.md).

## Play and edit

1. Choose a factory preset and click the page to enable audio. Keys become
   available as their responses finish. Start with low monitor gain.
2. Play with the pointer or computer keyboard. Z and X change octave.
   Hold Space for sustain. Use Panic to stop hanging notes.
3. For Web MIDI, grant access, select an input and channel, and choose a
   velocity curve. Note messages, sustain and pitch bend are supported.
   CC121 releases the pedal and centers bend without releasing held keys.
4. Drag a knob vertically. Shift gives finer control. Double-click resets
   the value. Compare edits with A/B, undo and redo. Structural changes
   rebuild responses. Live controls affect playback without a rebuild.
5. Inspect strike position, radiation, spectrum, partials and decay.
   Level-match engine comparisons. Engine 3 includes 15 dB of attenuation.

## Save and export

Save stores a JSON preset. Open file imports settings from JSON or GBK.
The active process selects the engine. A bank import loads parameters,
without loading audio into a sampler. Both servers share local storage.

Choose rendered stereo for direct playback or mono string impulses for
dynamic excitation. Set the key range, sampling interval, rate and trim
threshold. Velocity layers apply to rendered banks. Monitor volume and
output protection are excluded. Export can run while you edit.

New installations use configurations/ and banks/ under corda_lab.
Existing installations reuse a legacy directory if its replacement is
absent. Keep distinct filenames when comparing engines.

See the [format guide](docs/FORMATS.md), [model](docs/MODEL.md),
[architecture](docs/ARCHITECTURE.md), [development guide](docs/DEVELOPMENT.md)
and [project checkpoint](../docs/STATUS.md).
