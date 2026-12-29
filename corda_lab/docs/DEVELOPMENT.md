# Development

Start at the [current checkpoint](../../docs/STATUS.md). Run commands
from the repository root. Python needs NumPy. Node.js checks browser
syntax and cross-language DSP. The lab has no build step.

```sh
./audit/check_all.sh
(cd corda_lab && python3 -m unittest -v)
```

The first command includes numerical reference generation, legacy import,
UI bindings, engine 3 integration, factory scans, earlier audits and the
application tests with an in-memory HTTP transport. The second runs
the application suite over real loopback sockets. If binding is denied,
record the limitation. Neither command certifies audio devices, browser
permissions or MIDI hardware. Keep all logs in develop/output/.

## Changing controls

1. Extend engine.PARAMETERS with a unique English ID, group, units,
   bounds or choices, default, help text and live flag. Add a matching
   data-slot to web/index.html. Include live only when unit responses
   are independent of the value.
2. Update the model and any corresponding browser computation. Check
   fingerprints, controls, analysis and both export modes. Add an input
   alias in legacy.py when renaming a persisted field.
3. Add a factory preset as a name and parameter overrides. Keep the
   reference cases stable and review sweep counts and baseline changes.
4. Test parameter boundaries, old configurations, browser parity and
   bank round trips. Update the format and model guides when relevant.

Keep the container schema, document version and synthesis engine ID
independent. Incompatible playback changes require a new engine ID.
Use [C1d](../../docs/C1d.md) to reproduce comparison signals.
