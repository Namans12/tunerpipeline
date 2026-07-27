# tagpipe — local music retag & rename pipeline

Runnable implementation of [TAGGING_PLAN.md](TAGGING_PLAN.md). Verifies MP3s by
audio fingerprint, fixes tags, embeds uniform HQ album art, fetches lyrics, and
renames everything to **`$Artist - $Song_name - $Album.mp3`** so each album
groups under one clean banner.

`--folder` is scanned **recursively** — every `.mp3` in the folder itself and
in any subfolders is picked up (skipping the pipeline's own `_pipeline` and
`_Unverified` dirs). Backups mirror the original subfolder layout, but
`retag` always writes the final renamed files flat into the top of `--folder`
(that's what produces the uniform per-album banner across a whole library —
identical basenames in different subfolders are tracked separately and never
confused with each other).

## Install

```bash
pip install -r requirements.txt
```

Optional but strongly recommended:
- **fpcalc (Chromaprint)** on PATH — https://acoustid.org/chromaprint — required for
  the fingerprint `verify` stage.
- **AcoustID application key** — register at https://acoustid.org/applications
  (⚠ the *user* key from acoustid.org/me does NOT work). Pass with `--key`,
  env `ACOUSTID_API_KEY`, or `{"acoustid_key": "..."}` in `<folder>/_pipeline/config.json`.
- **ffmpeg** — only needed to salvage fake-mp3 video containers (§13 of the plan).

## Usage

The one-shot entry point runs the safe stages and pauses for your review:

```bash
python -m tagpipe run --folder "/path/to/Music/SomeFolder"
```

That executes **audit → backup → verify → plan** and stops. Then:

1. **Review/edit `<folder>/_pipeline/plan.csv`** — this is the single source of
   truth. Fix albums/track numbers/years, set `lang` for non-English vocals,
   resolve rows whose `status` is `tie-check-me` or `unverified-*`.
2. Finish the pipeline:

```bash
python -m tagpipe art    --folder "<folder>"   # fetch one HQ cover per album
python -m tagpipe lyrics --folder "<folder>"   # LRCLIB lyrics with cleaned-query retries
python -m tagpipe retag  --folder "<folder>"   # DRY-RUN preview of tags + renames
python -m tagpipe retag  --folder "<folder>" --apply
python -m tagpipe check  --folder "<folder>"   # scripted post-run checklist
```

## Stages

| Stage | Writes | What it does |
|---|---|---|
| `audit` | `_pipeline/audit.csv` | Scans bitrate/duration/frames/art/lyrics; flags junk tags, oversized art, split banners, fake-mp3 video containers |
| `backup` | `<folder>_backup/` | Copies every mp3 before anything mutates (retag refuses `--apply` without it) |
| `verify` | `_pipeline/verify.csv` | AcoustID fingerprints; reads the **full candidate list** (polluted-cluster tie rule); `--quarantine` moves MISMATCH/NOMATCH/ERROR to `_Unverified/` with reasons logged |
| `plan` | `_pipeline/plan.csv` | Merges fingerprint identity + cleaned tags + iTunes/MusicBrainz canonical data (duration-checked, counterfeit-filtered, version qualifiers preserved) into one reviewable table |
| `art` | `_pipeline/art/` | One 3000×3000 master + ≤1200px q90 embed image per album; iTunes multi-country → Cover Art Archive fallback |
| `lyrics` | `_pipeline/lyrics/` | LRCLIB plain + synced lyrics; retries with cleaned query variants; skips DJ mixes/instrumentals by policy |
| `retag` | the MP3s | ID3v2.3/UTF-16 frames, junk frames stripped, byte-identical art per album, USLT kept or replaced, renames with NFC-casefold collision handling (dup → quarantine, keeps higher bitrate). Dry-run by default |
| `check` | — | Banner uniformity (md5 art, year, album-artist), naming convention, oversized art, USLT counts, and the wrong-song audit (final tags vs original filenames) |

## Safety model

- `retag` is **dry-run by default** and refuses `--apply` without a recorded backup.
- Nothing is ever guessed into tags: unverified rows keep `status=unverified-*`
  in plan.csv for you to decide; verification failures go to `_Unverified/`
  with reasons in `REASONS.txt`, never silently retagged.
- All network sources degrade gracefully (iTunes 403 rate-limit → MusicBrainz;
  missing fpcalc → pipeline continues with tag/filename identity only).

## Testing

See `.acentric/testing/` for the smoke-test procedure (generates fake MP3s with
ffmpeg and runs the offline stages end-to-end).

## Related Repositories

| Repo | Relationship |
|---|---|
| [`musicpipeline`](https://github.com/Namans12/musicpipeline) | Earlier Electron/TypeScript take on the same problem — fingerprint, fetch metadata, retag, rename |
| [`musicpipeline--best`](https://github.com/Namans12/musicpipeline--best) | Its most developed copy; the `claude` branch adds album-coherence and track-verification checks |

`tagpipe` is an independent Python rewrite, sharing no code with those. If you want a GUI, they have one; this is the CLI-first, safety-first version.
