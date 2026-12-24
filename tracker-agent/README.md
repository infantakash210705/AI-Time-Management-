# TimeAI tracker agent

Automatic time tracking: watches the active window and uploads it to your TimeAI server, where machine learning labels each segment.

```bash
python agent.py --api http://localhost:8080/api --email you@example.com --password '***'
python agent.py --dry-run --verbose          # see what would be sent, no server needed
python agent.py ... --no-titles              # privacy: application names only
python agent.py ... --ignore "bank|incognito|private"
```

* Python 3.9+, **no packages to install** (standard library only).
* Windows: built-in `ctypes`. macOS: `osascript` (grant Accessibility permission to your terminal). Linux (X11): `xdotool` and `xprop` (`sudo apt install xdotool x11-utils`); `xprintidle` is optional for idle detection. Wayland does not expose the active window to normal programs.
* Segments shorter than 20 s are dropped; 3 minutes without keyboard/mouse counts as a break.
* Not verified here: the OS window-capture code could not run in the headless build sandbox. The merging logic and the server side (`POST /api/time/auto/ingest`) are covered by automated tests; try `--dry-run --verbose` on your own machine first.
