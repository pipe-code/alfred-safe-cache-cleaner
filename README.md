<div align="center">
  <img src="workflow/icon.png" width="128" alt="Safe Cache Cleaner">
  <h1>Safe Cache Cleaner</h1>
  <p><strong>An Alfred workflow that reclaims disk space from developer caches — and only from caches that rebuild themselves.</strong></p>
</div>

---

Most "Mac cleaner" advice you find online is either useless or actively harmful:

| Popular advice | What it actually does |
|---|---|
| `sudo purge` | Flushes the disk cache held in RAM. Frees **zero** disk space, and your Mac runs slower for a while re-reading everything from the SSD. |
| `sudo rm -rf ~/Library/Caches/*` | Deletes caches belonging to apps that are open *right now*. Can corrupt app state, browser profiles and search indexes. macOS regenerates most of it within hours anyway. |
| `rm -rf /private/var/folders/*` | That's where live system caches live. Breaking it causes bizarre app failures and sometimes boot problems. |
| Tools promising to free "purgeable" space | APFS already manages that automatically and releases it under pressure. Counting it as a win is marketing. |

Meanwhile the space is almost always somewhere those tools never look: **developer caches**, which grow without bound and are never cleaned up automatically. A single `~/.npm/_cacache` can quietly reach 14 GB.

This workflow targets exactly those, and nothing else.

## What it looks like

```
cache

> Limpiar TODO lo seguro - libera 24.0 GB
      Enter para limpiar 9 caches - Alt para simulacro
> npm cache (_cacache) - 13.7 GB
      Paquetes descargados. npm lo reconstruye al instalar.
> Simuladores iOS huerfanos - 5.2 GB (14 simuladores)
      Solo runtimes que ya no existen. No toca simuladores activos.
> npx temporales (_npx) - 1.8 GB
> Puppeteer / Chrome headless - 1.7 GB
> Instaladores .ShipIt - 1.3 GB (4 carpetas)
> TypeScript cache - 130 MB
> node-gyp headers - 69.1 MB
> Homebrew downloads - 107 MB
  Playwright browsers - vacio
```

- **`Enter`** cleans the selected target
- **`Alt`+`Enter`** dry run — reports exactly what it *would* delete, touches nothing

## Install

Download [`Safe-Cache-Cleaner.alfredworkflow`](../../releases/latest) and double-click it. Requires Alfred 5 with the Powerpack.

Then type `cache` in Alfred.

Nothing else to configure. Uses only `/usr/bin/python3` and `/usr/bin/du`, both shipped with macOS.

## What it cleans

| Target | Rebuilt by |
|---|---|
| `~/.npm/_cacache` | npm, on next install |
| `~/.npm/_npx` | npx, per invocation |
| `~/.npm/_logs` | npm, on next error |
| `~/.cache/puppeteer` | Puppeteer re-downloads its browser |
| `~/Library/Caches/ms-playwright` | Playwright re-downloads its browsers |
| `~/Library/Caches/typescript` | tsc / language server |
| `~/Library/Caches/node-gyp` | node-gyp, on next native build |
| `~/Library/Caches/*.ShipIt` | Squirrel updaters (Figma, Notion, Discord…) — these are installers for updates **already applied** |
| `~/Library/Caches/Homebrew` | `brew`, on next install |
| Orphaned iOS simulators | `xcrun simctl delete unavailable` — only runtimes that no longer exist |

## What it deliberately does NOT clean

This list matters as much as the one above, and the reasoning lives in `targets.py` so it doesn't get lost:

| Not touched | Why |
|---|---|
| `~/Library/Caches` as a whole | Holds live state for running apps |
| `~/Library/Developer/Xcode/iOS DeviceSupport` | Regenerating it takes a very long time on next device connect |
| `~/.gradle/caches` | Would re-download every dependency on the next build |
| **Active** iOS simulators | They hold installed-app data — even a 3 GB one stays if its runtime exists |
| Chrome / Slack / Figma Application Support | Those are *profiles*, not caches |

## Safety design

Cleaning caches is a destructive operation, so the workflow is built to fail closed:

- **Closed-set dispatch.** The value coming from the Script Filter is looked up in a dictionary of known target IDs. It is never interpolated into a path. Passing `rm -rf /` or `../../../etc` yields `Objetivo desconocido`.
- **Path guard on every delete.** `guard()` in [`targets.py`](workflow/targets.py) rejects any path that is `/`, is `$HOME` itself, resolves outside `$HOME`, or sits fewer than two levels below `$HOME`. Symlinks and `..` are resolved with `realpath` *before* the check, so `~/.npm/_cacache/../../../..` is caught.
- **Simulators filtered by availability, never by size.** A simulator with `isAvailable: true` is never deleted.
- **Dry run built in**, not bolted on — `Alt`+`Enter` on any row.
- **No `sudo`, ever.** Everything lives under `$HOME`.

## Performance

`du` over a 14 GB cache takes about 7 seconds, which is far too slow to block Alfred's window.

Measurement therefore runs in a **detached background process** while the Script Filter returns immediately with the last known values, tagged `· midiendo…`, and asks Alfred to re-poll via `rerun`. Fresh numbers land within a few seconds without the window ever feeling stuck. Opening is ~0.08 s.

Two details this got right the hard way:

- The **`cache` field in the Script Filter JSON is deliberately absent.** Setting it stacks Alfred's own result caching on top of the measurement cache, and the workflow then shows pre-deletion sizes after a clean.
- **`clean.py` invalidates `sizes.json` when it finishes** a real (non-dry) run. Without that, reopening the workflow reports the sizes from before the deletion.

## Customising

[`workflow/targets.py`](workflow/targets.py) is the single source of truth — both scripts read it. Add an entry and it shows up in Alfred automatically:

```python
{
    "id": "mytool",
    "label": "MyTool cache",
    "kind": "dir",                       # "dir" | "glob" | "cmd"
    "path": os.path.join(HOME, ".cache/mytool"),
    "note": "Regenerated on next run.",
},
```

Only add caches the owning tool rebuilds on its own. `guard()` will refuse anything dangerous regardless, but it's a backstop, not a substitute for judgement.

## Testing from the terminal

```bash
cd workflow
./clean.py --list          # list targets with live sizes
./clean.py all --dry       # full dry run, deletes nothing
./clean.py npm --dry       # dry run for one target
./clean.py npm             # actually clean one target
```

## License

MIT — see [LICENSE](LICENSE).
