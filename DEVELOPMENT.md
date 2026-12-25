# Development

Setting up, running and building ClearBudget. Commands are PowerShell from the
repository root unless a step must run on macOS or Linux.

## Tools

| Tool | For | Get it |
|---|---|---|
| Python 3.11 or newer | everything | python.org or `winget install Python.Python.3.12` |
| `requirements.txt` | runtime: PySide6 Essentials, bcrypt, keyring | `pip` (below) |
| `requirements-dev.txt` | PyInstaller, pytest, pytest-cov, black, flake8, ruff; pywin32 on Windows | `pip` (below) |
| Pillow | `generate_icons.py` only; deliberately not in requirements | `pip install pillow` |
| Xcode command-line tools, Homebrew | macOS build | Apple; brew.sh. `builddmg.py` brew-installs `create-dmg` and `fileicon` if missing |
| flatpak, flatpak-builder | Linux build | `build_flatpak.sh` installs them via apt, dnf or pacman |

```powershell
python -m venv venv
venv\Scripts\python.exe -m pip install --upgrade pip
venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt
```

Name the venv `venv`: `build_flatpak.sh` activates `./venv` by that name.

## Run from source

```powershell
venv\Scripts\python.exe main.py
```

The log is `logs\clearbudget.log` inside the data directory:
`%LOCALAPPDATA%\ClearBudget` on Windows, `~/Library/Application Support/ClearBudget`
on macOS, `$XDG_DATA_HOME/clearbudget` (default `~/.local/share/clearbudget`)
on Linux. A surviving legacy `~/.clearbudget` is used instead until it has been
migrated. `CLEARBUDGET_HOME` overrides all of them; set it for any experiment so
your own budgets stay untouched.

Testing is in [TESTING.md](TESTING.md).

## Build scripts

### Windows: `buildexe.py` then `buildinstaller.py`

`python buildexe.py`:

1. Runs `stamp_version.py`.
2. Deletes `ClearBudget.spec`, `dist-pyinstaller\` and `build\`.
3. Runs `shrink_artwork.py`, which writes the view and tray pictures into
   `build\artwork\` at the size the app draws them (256 px on the longest
   edge); the full-size masters at the root (most 1254 px square) are left
   alone.
4. Runs PyInstaller (onedir, windowed), embedding `ClearBudget.ico` as the exe
   icon and staging the package, the shrunk artwork and `VERSION`, with the
   `--exclude-module` list from `build_prune.py`.
5. Runs `build_prune.py` over the folder: drops the Qt libraries, plugins,
   translations and tools the app never loads, then reads the import table
   of every binary left and fails if one needs something that went.
6. Produces `dist-pyinstaller\ClearBudget\ClearBudget.exe`.

`python buildinstaller.py` (refuses to run off Windows):

1. Runs `stamp_version.py`.
2. Runs `installer.build_payload`, which zips `dist-pyinstaller\ClearBudget\`
   deterministically into `installer\payload\payload.zip` plus
   `manifest.json` (path, size and SHA-256 per file).
3. Writes a PyInstaller spec into `build\installer\` that filters the
   collected binaries and data through `build_prune.should_prune`, since a
   single-file build has no folder to prune afterwards.
4. Runs PyInstaller (onefile, windowed) on that spec with the payload,
   `LICENSE`, `LICENSE-GPL-3.0.txt`, the icons and the shrunk theme artwork, into
   `dist-installer.build\`.
5. Moves the result to `dist-installer\ClearBudgetSetup.exe`, the per-user
   installer that ships.

Both builds, the DMG and the Flatpak apply the same `build_prune.py` rules;
`tests/structural/test_bundle_prune.py` holds that nothing the app imports is
on them.

### macOS: `python builddmg.py`

1. Checks the platform and tools (brew-installs any missing), that every
   `requirements.txt` package is in the venv and the notarization
   credentials: keychain profile `ClearBudget` (`APPLE_KEYCHAIN_PROFILE`) or
   `APPLE_ID` plus an app-specific `APPLE_APP_PASSWORD`.
2. Cleans `build/`, `dist/` and earlier DMG output.
3. Builds the signed `.app` with PyInstaller and an `.icns` from
   `dmg_icon.py`, staging the artwork from `shrink_artwork.py`; a missing
   asset fails the build.
4. Prunes the bundle with `build_prune.py`; strips stray `.o` files; signs
   with the hardened runtime; notarizes and staples the `.app`.
5. Builds the DMG with `create-dmg`; signs, notarizes, staples and verifies
   it.
6. Produces `clearbudget.dmg`.

`ALLOW_UNNOTARIZED=1` builds a local test image that must never be released.

### Linux: `./build_flatpak.sh`

1. Activates `./venv`.
2. Installs `flatpak` and `flatpak-builder` if missing.
3. Adds Flathub and installs the Freedesktop runtime and SDK.
4. Downloads the `requirements.txt` wheels on the host, so the sandbox build
   is offline.
5. Runs `shrink_artwork.py` on the host (the venv has PySide6).
6. Writes the launcher, desktop file, metainfo and manifest. The manifest
   installs the wheels into `/app`, then runs `build_prune.py` over the
   installed `PySide6` package.
7. Builds with `flatpak-builder` and installs it for the user.
8. Produces `clearbudget.flatpak` (skip with `--no-bundle`).

```bash
./cleanup_flatpak.sh                        # optional: uninstall and purge Flatpak output only
flatpak install --user clearbudget.flatpak  # on the target machine
flatpak run com.oliverernster.clearbudget
```

## Generated assets

| Output | Made by | From |
|---|---|---|
| `ClearBudget_<size>.png` (seven sizes), `ClearBudget.ico` | `generate_icons.py` | `ClearBudget.png`, 1024x1024 |
| `docs/donate.png` | `generate_icons.py` | `donate.png` |
| `.icns` and DMG icons | `dmg_icon.py`, during `builddmg.py` | `ClearBudget.png` |
| version tokens and asset hashes in `docs/` | `stamp_version.py` | `VERSION` and the asset files |

The derived icons are committed and never regenerated by a build. The sized
PNGs are capitalised; Windows and macOS hide a case change but Linux does not,
so if `ls` and `git ls-files` disagree, believe `git ls-files`.

## Versioning

`VERSION` at the root is the single source, read by `clear_budget/version.py`,
`pyproject.toml` and the build scripts. `stamp_version.py` copies it into
`docs/` only and hashes local stylesheet and script links; both Windows builds
run it and `python stamp_version.py` restamps without building. Root markdown carries no version data.

## Cutting a release

1. Bump `VERSION`.
2. Run the gate in [TESTING.md](TESTING.md) and read each exit code.
3. Build on each platform; the Windows builds restamp `docs/`.
4. Commit, including the stamped `docs/`.
5. Tag the commit `v` plus the contents of `VERSION`.
6. Publish a GitHub release with the three artefacts; the app's update check
   reads the latest release.

## Standing rules

- Never write a version string anywhere but `VERSION`.
- No source file over 400 lines; aim well under it (`test_loc_limits.py`).
- Coverage stays at 100% line and branch for what is gated.
- Read exit codes, never output text.
- No magic numbers: derive from data, configuration or a named constant.
- Colours live in one home (`test_colour_source.py`).
- Respect the layer boundaries in [ARCHITECTURE.md](ARCHITECTURE.md).
- Point every probe at `CLEARBUDGET_HOME`, never the real data directory.

---

See also [README.md](README.md), [ARCHITECTURE.md](ARCHITECTURE.md) and
[TESTING.md](TESTING.md).
