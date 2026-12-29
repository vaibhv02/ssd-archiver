# SSD Auto-Archiver

Automatically archive inactive files from your Mac to an external SSD whenever it's connected. Includes SHA-256 integrity verification, a searchable JSON index, category-based ZIP archives, and a macOS LaunchAgent for zero-touch automation.

---

## Features

- **Auto-detection** — fires when the configured SSD is plugged in (via macOS LaunchAgent watching `/Volumes`)
- **Inactivity threshold** — only archives files not modified in the last 7 days (configurable)
- **SHA-256 verification** — every copied file is hash-verified before being marked archived
- **Searchable index** — `index.json` + `index.csv` on the SSD; no full-disk scan needed for queries
- **Category ZIP archives** — files grouped into `PDFs.zip`, `Images.zip`, `SourceCode.zip`, etc.
- **Safe by default** — originals are never deleted without your explicit confirmation
- **Resume support** — if the SSD disconnects mid-session, progress is saved and resumed next time
- **stdlib only** — no pip dependencies beyond Python 3.9+

---

## Requirements

- macOS (uses `diskutil`, `lsof`, `launchctl`)
- Python 3.9+

---

## Installation

```bash
git clone https://github.com/vaibhv02/ssd-archiver.git
cd ssd-archiver
pip install -e .
```

This installs three CLI commands: `ssd-archive`, `ssd-search`, `ssd-setup`.

> **macOS note:** pip may install the scripts to `~/Library/Python/3.x/bin`. Add it to your PATH if the commands aren't found:
> ```bash
> echo 'export PATH="$PATH:$HOME/Library/Python/3.9/bin"' >> ~/.zshrc && source ~/.zshrc
> ```

---

## Quick Start

**1. Connect your SSD and run setup:**
```bash
ssd-archive --setup
```
Detects external volumes, lets you select your SSD, and writes `~/.ssd-archiver/config.json`.

**2. Run a manual archive:**
```bash
ssd-archive
```
Scans source dirs, copies inactive files, verifies hashes, and asks whether to delete originals.

**3. Enable auto-run on SSD connect:**
```bash
ssd-archive --install-agent
```
Installs a LaunchAgent that fires `ssd-archive --auto` every time the SSD mounts.

The agent runs through a small app, `~/Applications/SSD Archiver.app`, which the installer builds and signs. Give **that app** Full Disk Access (System Settings → Privacy & Security → Full Disk Access → +). Without it, macOS blocks writes to the SSD and reads from Downloads. Don't grant Full Disk Access to `python3`, because that covers every Python script on the Mac. Re-running `--install-agent` rebuilds the app, so you may need to grant access again.

---

## Commands

### `ssd-archive`

```
ssd-archive               # interactive run (asks before deleting originals)
ssd-archive --auto        # non-interactive (used by LaunchAgent, keeps originals)
ssd-archive --setup       # first-time config
ssd-archive --install-agent    # install macOS LaunchAgent
ssd-archive --uninstall-agent  # remove LaunchAgent
ssd-archive --verbose     # debug logging
```

### `ssd-search`

```
ssd-search --stats
ssd-search --file "report"
ssd-search --category PDFs
ssd-search --month 2026-06
ssd-search --larger-than 1073741824      # > 1 GB
ssd-search --original-path "Developer/TwitterAutomation"
ssd-search --extension .py
ssd-search --detail "data.csv"           # full record
ssd-search --category SourceCode --json  # raw JSON output
```

---

## Archive Structure (on SSD)

```
Archive/
├── 2026/
│   └── 06/
│       ├── PDFs/
│       ├── Images/
│       ├── SourceCode/
│       ├── Datasets/
│       ├── Models/
│       ├── Videos/
│       ├── Audio/
│       ├── Archives/
│       ├── Documents/
│       └── Miscellaneous/
├── index/
│   ├── index.json     ← searchable index (source of truth)
│   └── index.csv
├── reports/
│   └── 2026-06-20_14-30-00.json
└── zip/
    ├── PDFs.zip
    ├── SourceCode.zip
    └── ...
```

---

## Config (`~/.ssd-archiver/config.json`)

```json
{
  "ssd": {
    "uuid": "228B670B-2350-403C-AB05-A7BA721AFEF9",
    "label": "M.2 SSD",
    "serial": "TSD302"
  },
  "source_dirs": [
    "/Users/you/Downloads",
    "/Users/you/Developer"
  ],
  "exclusions": ["node_modules", ".git", "__pycache__", "venv"],
  "inactivity_days": 7
}
```

See `config.example.json` for the full template.

---

## File Categories

| Category      | Extensions |
|---------------|------------|
| PDFs          | `.pdf` |
| Images        | `.jpg` `.jpeg` `.png` `.gif` `.heic` `.psd` `.svg` … |
| Videos        | `.mp4` `.mov` `.avi` `.mkv` … |
| Audio         | `.mp3` `.wav` `.flac` `.aac` … |
| SourceCode    | `.py` `.js` `.ts` `.go` `.rs` `.sh` `.sql` `.html` … |
| Datasets      | `.csv` `.parquet` `.sqlite` `.pkl` `.npy` … |
| Models        | `.pt` `.onnx` `.gguf` `.safetensors` … |
| Archives      | `.zip` `.tar` `.gz` `.7z` … |
| Documents     | `.docx` `.pdf` `.md` `.xlsx` `.pptx` … |
| Miscellaneous | everything else |

---

## Safety Rules

- Files modified within the last 7 days are never archived
- Files currently open by another process are skipped
- Files are never overwritten on the SSD (conflicts get a unique suffix)
- The same file is never archived twice (SHA-256 deduplication)
- Originals are never deleted without explicit user approval (`yes` prompt)
- If the SSD disconnects mid-session, the source files are untouched

---

## License

MIT
