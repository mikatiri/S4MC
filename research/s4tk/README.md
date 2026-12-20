# S4TK PACKAGE research runner

This standalone, research-only CLI validates one PACKAGE at a time with the pinned
`@s4tk/models` 0.6.14 dependency. It does not change the input, extract files,
or store game/mod payloads in the repository. Output packages are created only
in a new directory supplied with `--output-dir`.

It is **not** an OS sandbox and does not impose an OS-level RSS limit. The
runner does enforce bounded input/index/resource/decompression limits, validates
the DBPF header and every index entry before S4TK parsing, and runs parsing in
a time-limited child process. Do not treat this research tool as a general
untrusted-file service. Current limitations and test evidence are recorded in
`../../docs/TECHNICAL_RESEARCH.md`.

## Requirements

- Node.js 20.0.0 or newer and npm.
- Run from the repository root; install the research-only dependencies with:

  ```sh
  npm ci --prefix research/s4tk
  npm test --prefix research/s4tk
  ```

- The pinned dependency overrides use `fast-xml-parser@5.12.1` and
  `file-type@21.3.2`. A small `patch-package` patch adapts the transitive
  `@jimp/core@0.22.12` image detector to `file-type`'s ESM API. The lockfile
  installs this patch automatically.

- For large FullBuild/DeltaBuild packages:

  ```sh
  node research/s4tk/validate-package.cjs \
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

The runner limits the input to 512 MiB, index to 150,000 entries, stored and
decompressed resources to 128 MiB each, aggregate declared decompression to
1 GiB, and compression ratio to 1024:1. The worker has a 15-minute timeout and
4 GiB V8 old-space cap. These are defensive project limits, not DBPF format
standards; the V8 heap cap is not an OS RSS cap. The source is opened and read
once into a snapshot, then passed to the worker over stdin. Output parents are
canonicalized before checking that output stays outside the source root.

The memory report includes worker checkpoint RSS/heap snapshots and maximum
RSS in KiB; the parent process holding the input snapshot is not included in
those worker measurements. FullBuild and DeltaBuild round-trips passed with
these limits on macOS ARM64. Eagerly materializing every extracted XML tuning
from the 47k-entry Combined Tuning DOM previously exceeded a 4 GiB heap, so
the runner counts DOM records without creating a second array of tuning models.

PowerShell syntax for a Windows run (replace the paths with the local game
installation and a new output directory outside it):

```powershell
node research/s4tk/validate-package.cjs `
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

The runner requires Node.js `>=20.0.0`, matching `file-type@21.3.2`. The
locked dependency tree currently reports zero npm audit vulnerabilities.
Two transitive package manifests omit the `license` field, although their
accompanying LICENSE files were checked and contain MIT terms; distribution
notice review remains necessary. Windows behavior is unverified, and the runner
still lacks OS-level isolation/RSS enforcement. Do not bundle it as a production
package service based solely on these macOS checks. See
`../../docs/TECHNICAL_RESEARCH.md` for the detailed risk register.
