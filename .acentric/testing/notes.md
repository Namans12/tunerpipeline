# Testing tagpipe

## Smoke test (offline, deterministic)

```bash
bash .acentric/testing/smoke_test.sh
```

Generates a messy 4-file fake library with ffmpeg (promo album tag, wrong year,
URL junk in title, curly apostrophe, 2 MB oversized art, junk COMM/PRIV frames),
runs `audit → backup → plan --offline`, simulates the human plan.csv review,
then `art → retag (dry + apply) → check`, and asserts the final
`$Artist - $Song_name - $Album.mp3` filenames exist. Expected final output:
`SMOKE TEST PASSED` and `check` reporting no problems.

## Live network checks (optional, needs internet)

```bash
python3 - <<'EOF'
from tagpipe import util
from tagpipe.plan import enrich_itunes
print("LRCLIB:", bool(util.lrclib_get("Coldplay", "Yellow")))
print("iTunes:", enrich_itunes("Coldplay", "Yellow", 269))
EOF
```

Expected: LRCLIB True; iTunes returns Parachutes / track 5/10 / 2000 with
`duration_ok: True`. If iTunes returns None with a rate-limit message, that is
the documented 403 degradation path — MusicBrainz fallback still works.

## Fingerprint stage

`verify` requires `fpcalc` (Chromaprint) on PATH and an AcoustID **application**
key (env `ACOUSTID_API_KEY`). Without fpcalc it exits 1 with a clear message and
the rest of the pipeline still functions (identity falls back to tags/filename).
