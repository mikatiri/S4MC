# S4TK PACKAGE research runner

This standalone, research-only CLI validates one PACKAGE at a time with the pinned
`@s4tk/models` 0.6.14 dependency. It does not change the input, extract files,
or store game/mod payloads in the repository. Output packages are created only
in a new directory supplied with `--output-dir`.

It is **not** an OS sandbox and does not currently enforce input-size,
decompressed-size, resource-count, CPU-time, or memory limits. Do not use it
with untrusted PACKAGE files. Security observations and proposed future limits
are recorded in `docs/TECHNICAL_RESEARCH.md`.

## Requirements

- Node.js 18.16.0 or newer and npm.
- Run from the repository root; install the research-only dependencies with:

  ```sh
  npm ci --prefix research/s4tk
  ```

- For large FullBuild/DeltaBuild packages, use a 4 GiB Node heap and enable
  explicit garbage collection:

  ```sh
  node --expose-gc --max-old-space-size=4096 research/s4tk/validate-package.cjs \
    --source game \
    --source-root "/Applications/EA Games/The Sims 4.app/Contents/Data/Simulation" \
    --input "/Applications/EA Games/The Sims 4.app/Contents/Data/Simulation/SimulationFullBuild0.package" \
    --output-dir "/tmp/s4mc-s4tk-fullbuild"
  ```

Use a different, not-yet-existing output directory for each run. To require
and report the Combined Tuning resource, add `--require-combined` and
`--combined-tgi 62E94D38:00000000:F1352E740C4710BA`. Run FullBuild and
DeltaBuild as separate invocations with `--source game`; never combine their
entries into one package for this test.

For a user mod, pass exactly one `.package`, explicitly label it
`--source user-mod`, and set `--source-root` to the `Mods` directory. The tool
rejects `.ts4script` inputs and refuses an output directory inside the source
root. It records only the source label, relative input path, TGI values, type
counts, hashes, Combined Tuning structure counts, and memory measurements.

The runner checks resource counts and the complete TGI set across two writes,
preserves unknown/raw compressed payloads byte-for-byte, and hashes one
recognized resource per parsed class to detect semantic changes. For
Combined Tuning it detects the original on-disk XML or DATA signature from the
DBPF index, validates S4TK's parsed tuning DOM, compares group/tuning counts
and normalized XML hashes after both writes, and reports the resulting on-disk
format. It also reports whether the two serialized PACKAGE files are byte
identical and whether the first output is byte-identical to the input; a
mismatch is diagnostic, not itself a failure if resource and semantic checks
pass.

The memory report includes checkpoint RSS/heap snapshots and Node's
maximum RSS in KiB. These are measurements of the whole process, not a
per-resource memory profile. Full DeltaBuild parsing and two writes passed
with a 4 GiB V8 heap; eagerly materializing every extracted XML tuning from its
47k-entry Combined Tuning DOM exceeded that heap, so the runner counts DOM
records without creating a second array of tuning models.

PowerShell syntax for a Windows run (replace the paths with the local game
installation and a new output directory outside it):

```powershell
node --expose-gc --max-old-space-size=4096 research/s4tk/validate-package.cjs `
  --source game `
  --source-root "C:\path\to\The Sims 4\Contents\Data\Simulation" `
  --input "C:\path\to\The Sims 4\Contents\Data\Simulation\SimulationFullBuild0.package" `
  --output-dir "C:\Temp\s4mc-s4tk-fullbuild"
```

Node's official Windows installers are documented, but neither this
PowerShell command nor the runner has yet been executed on Windows.

The current research host is macOS ARM64. Node/npm and the S4TK dependency
were previously run on macOS, but this does not certify Windows behavior.
Windows instructions and current validation limits are recorded in
`docs/TECHNICAL_RESEARCH.md`.

The package engine requirement is Node.js `>=18.16.0`. The runner's current
runtime guard checks only the major version, so Node 18.0–18.15 may pass that
guard despite being below the documented minimum. This mismatch is not a
Windows-compatibility result and should be corrected and tested before the
runner is used as an integration component.

The locked dependency tree is research-only, not production-ready: `npm audit`
reported seven advisories (one low, six moderate). Two transitive package
manifests omit the `license` field, although their accompanying LICENSE files
were checked and contain MIT terms. Do not feed untrusted PACKAGE files to
this runner or bundle these dependencies until security and distribution
notice reviews are complete.
