# Music Library Retag & Rename Playbook

> **Runnable implementation:** this playbook is implemented as the local `tagpipe` pipeline in this repo — see [README.md](README.md). Start with `python -m tagpipe run --folder "<your folder>"`.

> **A generic, repeatable pipeline for any folder of MP3s.**
> **Goal:** Verify every track by audio fingerprint (never trust filenames), fix all tags/metadata, embed one uniform HQ album art per album, keep/repair USLT lyrics, and rename every file to:
> **`$Artist - $Song_name - $Album.mp3`**
> so that sorting by album groups every album under a single clean banner.
>
> **Per-run configuration** (set these once at the top of every script):
>
> | Variable | Meaning | Example |
> |---|---|---|
> | `FOLDER` | Folder being processed | `D:\Music\SomeArtist` |
> | `BACKUP` | Backup destination (outside `FOLDER`) | `D:\Backups\SomeArtist` |
> | `API_KEY` | AcoustID **application** key | see §0 |
> | `EXPECTED` (§11 only) | Expected vocal language for language-checked folders | `hi` |

---

## 0. Required Packages & Tools (complete toolchain)

Everything the scripts in this document need, in one place.

| Tool / Package | What it's for | Install |
|---|---|---|
| **Python 3** | Runs all scripts | python.org |
| **mutagen** | Read/write ID3 tags, art (APIC), lyrics (USLT) | `pip install mutagen` |
| **pyacoustid** | AcoustID fingerprint matching from Python | `pip install pyacoustid` |
| **requests** | iTunes art API, LRCLIB lyrics API, raw AcoustID lookups | `pip install requests` |
| **fpcalc (Chromaprint)** | Generates audio fingerprints (the "listening") | [acoustid.org/chromaprint](https://acoustid.org/chromaprint) → put `fpcalc` on PATH |
| **ffmpeg** | Cuts audio windows for Whisper; general audio decode; salvaging mislabeled video containers | [ffmpeg.org](https://ffmpeg.org) or `winget install ffmpeg` |
| **faster-whisper** | Speech recognition for language/lyric verification (§10–11) | `pip install faster-whisper` |
| **robocopy / rsync** | Backups before retagging | Built into Windows / Unix |

One-shot install of everything pip-based:

```powershell
pip install mutagen pyacoustid requests faster-whisper
```

**API keys / services (all free, no key unless noted):**

| Service | Used for | Key |
|---|---|---|
| AcoustID lookup API | Fingerprint → song identification | Register an **application** key at acoustid.org/applications. ⚠️ The *user* key shown on acoustid.org/me does **NOT** work for lookups — always use an application key. |
| iTunes Search API | HQ album art (up to 3000×3000), canonical release data | No key needed (rate-limits under heavy use — see §15) |
| LRCLIB (`lrclib.net/api`) | USLT lyrics (plain + synced) | No key needed |
| MusicBrainz + Cover Art Archive | Album linkage for strict verification; art fallback | No key needed |

---

## 1. Step 0 — Backup & Audit (per folder, before anything else)

1. **Backup first, always.** The retag script rewrites tags in place and renames files:
   `robocopy "<FOLDER>" "<BACKUP>" *.mp3` (or `rsync -a`).
2. **Scan every file** and record: bitrate, duration, all ID3 frames present, embedded art size, USLT presence. This audit drives the plan; typical problems to look for:

| Problem class | Symptom |
|---|---|
| Wrong album tag | Compilation/promo album names ("Promo Only…", "Hot Party…", "Kiss Kiss Play…") on singles that belong to a studio album |
| EP/single tag instead of album | Track banners separately from the album it belongs to |
| 1-track "albums" | Live/remix tracks tagged as their own single-track album instead of deluxe-edition track positions |
| Wrong year splits the banner | One track in an album with a different `TDRC` than the rest |
| Typos | In filename **and** title tag (fix both) |
| Oversized embedded art | Multi-MB APIC frames bloat files and break some players |
| Inconsistent art within one album | Different image bytes per track → players split the banner |
| Inconsistent casing / curly quotes | `Of` vs `of`, `Don’t` vs `Don't` in names vs tags |
| Junk in tags | Ripper URLs/uploader credits baked into album — or **title/artist** fields |
| Fake files | Video containers or different songs entirely hiding under a `.mp3` name (§15) |

3. Establish which official releases the folder actually contains (MusicBrainz/Apple Music). Often a messy dump is exactly N complete releases — knowing that turns the whole job into filling in canonical tracklists.

---

## 2. Step 1 — Fingerprint Verification (listen & identify)

Before writing any tags, verify each file's audio actually is the song its name claims, using acoustic fingerprinting (this identifies the recording from the waveform, not the filename).

```python
# verify_fingerprints.py — run FIRST, writes verification report
import acoustid, glob, os

API_KEY = "<your AcoustID application key>"
FOLDER = r"<folder being processed>"

for f in sorted(glob.glob(os.path.join(FOLDER, "*.mp3"))):
    try:
        results = list(acoustid.match(API_KEY, f))
        if results:
            score, rid, title, artist = results[0]
            flag = "OK " if score > 0.90 else "CHECK"
            print(f"{flag} {score:.2f}  {os.path.basename(f)}  ->  {artist} - {title}")
        else:
            print(f"NO MATCH  {os.path.basename(f)}")
    except Exception as e:
        print(f"ERROR  {os.path.basename(f)}: {e}")
```

**Rules:**

- Any file scoring < 0.90 or matching a different song gets **moved to the `_Unverified\` quarantine folder** (§14) and excluded from the batch retag until manually confirmed.
- **A top hit that contradicts the filename is a *tie*, not a verdict.** AcoustID clusters are sometimes polluted with wrong labels attached to correct audio — the same file can return both a wrong title AND the correct one at 0.98. Always inspect the **full candidate list** for the expected song; break ties by duration and by listening (Whisper keyword match, §10–11).
- **Cross-check every accepted match against the original filename and duration** — even (especially) in bulk runs. Fingerprint and text-search hits are leads, not verdicts; a post-run audit comparing final tags against words in the original filename catches silent wrong-song tagging.
- Expect live recordings to score lower than studio tracks — verify those by ear/duration against the official tracklist.
- **Strict pass for full confidence:** score ≥ 0.95 **and** exact title match **and** MusicBrainz release-group linkage (`meta=releasegroups`) to the intended album **and** duration within ±4 s of the official recording.
- **No AcoustID coverage (very new releases):** download the iTunes 30-second preview clips of candidate songs and slide-correlate raw Chromaprint fingerprints against the local file (`fpcalc -raw`, bit-similarity ≥ ~0.9 = match). This identifies tracks definitively without any database.

---

## 3. Step 2 — Canonical Metadata (the single source of truth)

Build a **plan table** before touching any file — one row per file — from official releases (MusicBrainz / Apple Music), never from memory:

| Column | Frame | Rule |
|---|---|---|
| Current filename | — | Exact, including typos/curly quotes |
| Title | `TIT2` | Official casing; version qualifier in parentheses, never stripped |
| Artist | `TPE1` | Official styling (watch lowercase words like "of") |
| Album Artist | `TPE2` | Same on every track of an album; for OST/compilation tracks set it to the actual artist (not "Various Artists") so it banners where you want |
| Album | `TALB` | Official album name; identical string on every track of the album |
| Track | `TRCK` | `n/total`, looked up — **never recalled from memory** (multi-disc releases make guessed positions wrong even for familiar albums) |
| Disc | `TPOS` | `d/total_discs` (usually `1/1` — verify, some albums are 2 discs) |
| Year | `TDRC` | One year per album; fix stragglers that split the banner |
| Genre | `TCON` | One value per album |
| Language | `TLAN` | ISO 639-2 (`hin`, `tam`, `eng`…) — set on every vocal track in multilingual libraries (§11) |

Flag every row that needs a retag (wrong album, wrong year, typo, etc.) so the diff is explicit before execution.

---

## 4. Step 3 — Tag Writing Rules

- Write **ID3v2.3 with UTF-16** encoding (best compatibility with Windows Explorer, WMP, and older players) and keep an ID3v1 fallback.
- **Set** these frames on every file: `TIT2`, `TPE1`, `TPE2`, `TALB`, `TRCK` (as `n/total`), `TPOS`, `TDRC`/`TYER`, `TCON`, `APIC` (front cover), `USLT`, and `TLAN` where applicable.
- **Strip** junk frames: `COMM` (promo/ripper comments), `TXXX` promo tags, `PRIV`, `POPM`, `WXXX`, duplicate `APIC` frames, and any second `USLT`.
- **Junk isn't only in the album field.** Ripper URLs (`www.something.com`), label names, and uploader credits can be baked into **title** or even **artist**. Inspect and clean all three text fields; where artist/title are swapped or polluted, rebuild them from the verified identity, not from the dirty field.
- Uniformity rule: for every file in the same album, `TALB`, `TPE2`, `TDRC`, `TCON`, `TPOS`, and the **art bytes** must be byte-identical. That is the exact condition players use to merge tracks under one album banner.

---

## 5. Step 4 — Album Art (HQ, one image per album)

One canonical JPEG per album, embedded identically into every track of that album:

1. **Primary source — iTunes Search API:** search `"<artist> <album>"`, take `artworkUrl100` and replace `100x100` with `3000x3000`.
2. Save the 3000×3000 master as `cover - <album>.jpg` in the folder, but **embed a 1200×1200 / quality-90 version (~200–400 KB)**. Multi-MB embedded art bloats files and makes some players choke.
3. **Fallback — MusicBrainz release-group → Cover Art Archive:** `coverartarchive.org/release-group/<mbid>/front-1200`.

```python
# fetch_art.py
import requests
def itunes_art(term, country="us"):
    r = requests.get("https://itunes.apple.com/search",
                     params={"term": term, "entity": "album",
                             "limit": 5, "country": country}).json()
    for a in r["results"]:
        print(a["collectionName"], "->", a["artworkUrl100"].replace("100x100", "3000x3000"))
```

**Art-fetching pitfalls (learned the hard way):**

1. **Karaoke/cover counterfeits squat on song names.** A text search for "artist + song" can return *"Studio Remix Album — Originally Performed by …"* knock-offs first. Never accept an art hit whose album name contains "Originally Performed", "Karaoke", "Tribute", "Made Famous By", or a generic "Greatest Hits Vol." by an unknown artist. If those dominate results, the **real album isn't on that store** — fall back to MusicBrainz → Cover Art Archive.
2. **Multi-artist credits hide releases.** "A & B – Song" may be stored as artist **A** with *"Song (feat. B)"* as the title, invisible to combined-artist queries. If a combined query returns nothing, retry with the primary artist alone; if that still fails, web-search the streaming stores and use the found collection ID with the iTunes `lookup` endpoint for exact data.
3. **Track/disc numbers must be looked up, never recalled from memory.**
4. **Regional storefronts matter**: some releases exist on only one country's store. Try `country=us/in/jp/gb/…` before concluding art doesn't exist.
5. **Never accept a match whose title disagrees with a trusted source title**, and never let an art/metadata lookup silently strip a version qualifier ("(After Hours Version)", "(Remix)") from the title.

---

## 6. Step 5 — USLT Lyrics

Policy:

1. **Keep** an existing USLT if it is non-empty and plausibly matches the (fingerprint-verified) song.
2. **Refetch** for: any retagged file (compilation rips often carry wrong/truncated lyrics) and any file whose title was corrected.
3. Source: **LRCLIB** (`https://lrclib.net/api/get?artist_name=...&track_name=...&album_name=...`) — free, no key, returns `plainLyrics` (use for USLT) and `syncedLyrics` (optionally store as `SYLT`/LRC).
4. **Retry with cleaned query variants** when the exact query misses: strip `feat./remix` brackets, split multi-artist credits, fix obvious tag typos in the artist name. Rigid queries miss a large fraction of lyrics that cleaned variants recover.
5. Normalize: `USLT` with `lang=` matching the sung language (`eng`, `hin`, …), empty description, UTF-16. Delete any duplicate USLT frames.
6. **Lyrics must match the sung language** — fetch the Tamil lyrics for the Tamil version, not the Hindi ones; verify the script of what you fetched with the Unicode-block check from §11.
7. **Policy for non-song content:** official songs & vocal remixes get lyrics; DJ mixes/mashups/instrumentals stay empty by design — that's a gap to accept, not fix.

---

## 7. Step 6 — Renaming (`$Artist - $Song_name - $Album.mp3`)

Rules:

- Official title casing (lowercase connectives per the official listing: "Not in the Same Way", "5 Seconds of Summer").
- Straight apostrophes (`Don't`, not `Don’t`); no curly quotes.
- No characters illegal on Windows: `< > : " / \ | ? *` — replace colons in album names with parentheses or drop them.
- Version qualifiers stay in the name: `Song (Live at …) - Album.mp3`.
- **Every finished file gets renamed** — including files whose tags were merely cleaned without a database identity; otherwise old junk filenames survive next to perfect tags.
- **Collision handling:** compare on normalized (Unicode-NFC, case-folded) names to avoid false duplicates from accented characters; when a genuine collision exists, keep the higher-bitrate copy and quarantine the other. Verify the final listing with a direct directory scan (off-by-one suffix-stripping bugs are real).

---

## 8. Step 7 — Execution Script (mutagen)

The plan table from §3 drives the script — keep it in a CSV/JSON next to the script rather than hardcoding, so the script never changes per folder.

```python
# retag.py — run AFTER fingerprint verification passes
import csv, os
from mutagen.id3 import (ID3, TIT2, TPE1, TPE2, TALB, TRCK, TPOS,
                         TDRC, TCON, TLAN, APIC, USLT)

FOLDER = r"<folder being processed>"
PLAN_CSV = os.path.join(FOLDER, "plan.csv")
# plan.csv columns:
# filename,title,artist,albumartist,album,track,track_total,disc,disc_total,year,genre,lang

# canonical art fetched in Step 4: cover - <album>.jpg per album
JUNK = ("COMM", "TXXX", "PRIV", "POPM", "WXXX")

def sanitize(name):
    for ch in '<>:"/\\|?*':
        name = name.replace(ch, "")
    return name

art_cache = {}
def art_for(album):
    if album not in art_cache:
        with open(os.path.join(FOLDER, f"cover - {sanitize(album)}.jpg"), "rb") as fh:
            art_cache[album] = fh.read()
    return art_cache[album]

with open(PLAN_CSV, newline="", encoding="utf-8") as fh:
    for row in csv.DictReader(fh):
        path = os.path.join(FOLDER, row["filename"])
        if not os.path.exists(path):
            print("MISSING:", row["filename"]); continue

        tags = ID3(path)
        old_lyrics = [f.text for f in tags.getall("USLT") if str(f.text).strip()]

        # strip junk + old art + old lyric dupes
        for junk in JUNK:
            tags.delall(junk)
        tags.delall("APIC"); tags.delall("USLT")

        tags.add(TIT2(encoding=1, text=row["title"]))
        tags.add(TPE1(encoding=1, text=row["artist"]))
        tags.add(TPE2(encoding=1, text=row["albumartist"]))
        tags.add(TALB(encoding=1, text=row["album"]))
        tags.add(TRCK(encoding=1, text=f'{row["track"]}/{row["track_total"]}'))
        tags.add(TPOS(encoding=1, text=f'{row["disc"]}/{row["disc_total"]}'))
        tags.add(TDRC(encoding=1, text=row["year"]))
        tags.add(TCON(encoding=1, text=row["genre"]))
        if row.get("lang"):
            tags.add(TLAN(encoding=1, text=row["lang"]))
        tags.add(APIC(encoding=0, mime="image/jpeg", type=3,
                      desc="Cover", data=art_for(row["album"])))
        if old_lyrics:  # keep existing lyrics; refetch pass handles the rest
            tags.add(USLT(encoding=1, lang=row.get("lang") or "eng",
                          desc="", text=old_lyrics[0]))

        tags.save(path, v2_version=3)   # ID3v2.3 for max compatibility

        new_name = sanitize(f'{row["artist"]} - {row["title"]} - {row["album"]}.mp3')
        new_path = os.path.join(FOLDER, new_name)
        if path != new_path:
            os.rename(path, new_path)
        print("DONE:", new_name)
```

---

## 9. Verification Checklist (run after every batch)

- [ ] Fingerprint report: every remaining main-folder file matched with score ≥ 0.90 (strict pass ≥ 0.95 + title + release-group + duration ±4 s where required)
- [ ] Album banner count equals the number of intended albums — verified via a tag scan, not by eye
- [ ] Every track in an album has **byte-identical** cover art (md5 per album)
- [ ] No embedded art over ~500 KB; largest file size sanity-checked
- [ ] `TPE2` (Album Artist) uniform per album
- [ ] Every vocal track has exactly one USLT frame (per the §6 policy)
- [ ] Track numbers written as `n/total`; albums play in official order
- [ ] All filenames follow `$Artist - $Song_name - $Album.mp3` — verified with a direct directory listing (catches truncation/suffix bugs)
- [ ] Post-run audit: final tagged artist/title cross-checked against words in the **original** filename; discrepancies investigated, not assumed fine
- [ ] Backup exists and file count matches
- [ ] `_Unverified\` quarantine folder in place; every quarantined file has a reason logged

---

## 10. Deep Listening — Version Disambiguation (original vs remix / live / acoustic / sped-up)

**The problem:** one fingerprint from the start of a file is not enough when a song has many official versions (album cut, feat. versions, live cuts, radio edits, extended mixes, sped-up/slowed edits). Alternate versions often share the **same intro**, so a single fingerprint window (fpcalc defaults to the first ~120 s) can match the wrong version with a high score.

**The fix — listen at multiple intervals via progressive-length fingerprints.**
⚠️ *Field-tested:* cutting windows from the **middle** of a song and looking them up returns **zero matches** — AcoustID can only match fingerprints anchored at the **start** of the track. So "multiple intervals" must be done as progressively longer fingerprints from the start: **60 s → 120 s → full track**. Each longer fingerprint covers more of the song; the score reflects how much of it agrees with the database recording. A remix that shares the intro will match at 60 s but its score **drops sharply** at full length, because the divergent second half disagrees.

```python
# verify_versions.py — progressive-length fingerprint verification
import subprocess, os, glob, time, json, requests
from mutagen.mp3 import MP3

API_KEY = "<your AcoustID application key>"
FOLDER  = r"<folder being processed>"

def lookup(fp, dur):
    r = requests.get("https://api.acoustid.org/v2/lookup", params={
        "client": API_KEY, "fingerprint": fp, "duration": int(dur),
        "meta": "recordings"}, timeout=30).json()
    best = [(res.get("score", 0), rec.get("title", "?"))
            for res in r.get("results", []) for rec in (res.get("recordings") or [])]
    return max(best) if best else (0.0, "NO MATCH")

for f in sorted(glob.glob(os.path.join(FOLDER, "*.mp3"))):
    total = int(MP3(f).info.length)
    scores = []
    for length in [60, 120, total]:
        out = subprocess.run(["fpcalc", "-json", "-length", str(length), f],
                             capture_output=True, text=True, check=True)
        j = json.loads(out.stdout)
        score, title = lookup(j["fingerprint"], j["duration"])
        scores.append((length, score, title))
        time.sleep(0.4)
    (l1, s1, t1), (l2, s2, t2), (l3, s3, t3) = scores
    same_title = t1 == t2 == t3
    drop = s1 - s3
    if same_title and s3 >= 0.90 and drop < 0.05:
        verdict = f"CONFIRMED full-track ({s1:.2f}/{s2:.2f}/{s3:.2f})"
    elif s1 >= 0.90 and (drop >= 0.15 or not same_title):
        verdict = f"!! INTRO MATCHES BUT SONG DIVERGES — remix/edit? ({s1:.2f}->{s3:.2f}, {t3})"
    else:
        verdict = f"?? weak/no match ({s1:.2f}/{s2:.2f}/{s3:.2f}) — identify manually"
    print(f"{os.path.basename(f)[:52]:52} {verdict}")
```

**Decision matrix:**

| Score pattern (60s / 120s / full) | Duration vs official | Verdict |
|---|---|---|
| High and **steady** (e.g. 0.98/0.98/0.98), same title | ✅ ±4 s | **Confirmed original** — the whole song is that recording |
| High and steady, same title | ❌ off by >10 s | Same recording family but an **edit** (radio/extended) — tag as that version explicitly |
| High at 60 s, **drops ≥0.15** by full length, or title changes | — | **Remix or alternate version** — intro shared, body diverges. Identify manually; put the version in the title, e.g. `Song (feat. X)` / `Song (Live at …)` |
| Weak/no match at every length | ~15–20% shorter than official | **Sped-up edit** — fingerprints fail on tempo shifts; keep only if you *want* the edit, and say so in the title |

**Duration-mismatch nuance:** files with a >15 s mismatch against the store's canonical single that *already carry* a version qualifier in their name ("Radio Edit", "Remix", "Mixed by …") are usually legitimately identified different mixes — don't force-quarantine them; flag for a manual listen if in doubt.

**Tagging rule for versions:** never leave a version ambiguous. The version goes in `TIT2` in parentheses — `(Acoustic)`, `(Live at …)`, `(feat. X)`, `(Sped Up)`, `(Edit)` — so two versions of the same song can never collide in a player. Two same-named files can be **different edits, not duplicates** — compare durations before deleting either.

---

## 11. Deep Listening — Language Verification (multilingual libraries)

**The problem:** film songs (especially Indian releases) are routinely issued in 3–5 language versions **on the same instrumental**. Because acoustic fingerprints are dominated by the tune, AcoustID/Shazam-style matching **cannot be trusted to tell a dub from the original**, and MusicBrainz clusters frequently mix the language versions together. The only reliable evidence is the **sung words themselves**.

**The fix — listen to the lyrics, not the tune:** run speech recognition (Whisper, free + local) on 2–3 vocal-heavy windows, let it auto-detect the language, and check the detected script — e.g. Devanagari vs Tamil vs Telugu vs Kannada — plus fuzzy-match the transcribed words against reference lyrics when available.

> **Model choice — field-tested:** the `base` model **hallucinates** on dense film-song production; use `small` minimum (`medium` = more accurate, slower). Practical rules:
> 1. Treat `language_probability < 0.5` as **inconclusive** — do not conclude anything from it.
> 2. **Script evidence outranks language-ID** — native-script characters in the transcript are hard evidence even when the probability is low.
> 3. Songs legitimately mix languages (English rap verses over Hindi hooks) — mixed windows are **expected**, not a failure.
> 4. When Whisper is inconclusive, fall back to **fingerprint + exact duration match against the language-specific album** — different language editions usually have different track counts/durations and are cleanly distinguishable by duration alone.

```python
# verify_language.py — vocal-language check via Whisper
import os, glob, subprocess, tempfile, unicodedata
from mutagen.mp3 import MP3
from faster_whisper import WhisperModel

FOLDER   = r"<folder being processed>"
EXPECTED = "hi"                        # hi | ta | te | kn | ... — what this folder SHOULD contain
WINDOWS  = [0.25, 0.50, 0.80]          # skip intros; sample verse/chorus/late verse
WIN_LEN  = 30

SCRIPTS = {  # Unicode block -> language it proves (extend as needed)
    "DEVANAGARI": "hi", "TAMIL": "ta", "TELUGU": "te", "KANNADA": "kn",
}
model = WhisperModel("small", compute_type="int8")

def detect_window(path, start):
    tmp = os.path.join(tempfile.gettempdir(), "langwin.wav")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "quiet", "-ss", str(start),
                    "-t", str(WIN_LEN), "-i", path, "-ac", "1", "-ar", "16000", tmp],
                   check=True)
    segments, info = model.transcribe(tmp, task="transcribe")
    text = " ".join(s.text for s in segments).strip()
    # script check beats language-ID: the written script cannot lie
    script_votes = set()
    for ch in text:
        try:
            block = unicodedata.name(ch).split()[0]
            if block in SCRIPTS: script_votes.add(SCRIPTS[block])
        except ValueError:
            pass
    return info.language, info.language_probability, script_votes, text[:80]

for f in sorted(glob.glob(os.path.join(FOLDER, "*.mp3"))):
    total = MP3(f).info.length
    langs, scripts = [], set()
    for frac in WINDOWS:
        lang, prob, sv, preview = detect_window(f, total * frac)
        langs.append(lang); scripts |= sv
    majority = max(set(langs), key=langs.count)
    ok = majority == EXPECTED and (not scripts or EXPECTED in scripts)
    print(f"{'OK ' if ok else '!! '} {os.path.basename(f)[:50]:50} "
          f"windows={langs} script={sorted(scripts) or '—'}")
```

**Interpretation:**

| Result | Meaning | Action |
|---|---|---|
| All windows = expected language, script agrees | Original-language version confirmed | Tag normally, set `TLAN` |
| Windows = a different language than the folder/tags claim | You have a **dub** | Retag honestly: album `<Film> (<actual language>)` |
| Windows disagree with each other | Multilingual song **or** an instrumental-heavy window landed on backing vocals | Re-run with different window positions (0.35/0.55/0.70); if still mixed, tag by the dominant language and note the mix |
| Whisper returns near-empty text on all windows | Windows hit instrumental sections | Widen `WIN_LEN` to 45 s or shift windows — don't conclude anything from silence |

**Rules for multilingual libraries:**

1. **Never trust the tune** to identify the language version — only the vocals. A fingerprint "match" between two language versions of the same song is expected, not proof.
2. **Set the `TLAN` frame** (ISO 639-2) on every track, and use the same code in `USLT` lang. Players ignore it, but it makes future audits scriptable.
3. **Album banner carries the language** when a release exists in multiple soundtrack versions: `<Film> (Telugu)` and `<Film> (Hindi)` are **different albums** — never mix their tracks under one banner.
4. **Lyrics in USLT must match the sung language** — verify the script of fetched lyrics with the same Unicode-block check.
5. When Whisper and the seller/source disagree, **Whisper wins** — it listened; the filename didn't.

---

## 12. Whisper as a General Identity Tiebreaker

Beyond language checks, Whisper settles **wrong-song disputes** definitively: transcribe a vocal window and match the sung words against the candidate songs' lyrics. Use it whenever:

- A fingerprint cluster returns two different song labels at similar scores (§2 tie rule).
- A file has no fingerprint match at all but a distinctive vocal.
- You need to confirm a suspected impostor (a transcript quoting another song's lyrics is conclusive evidence).

Keyword-match the transcript against candidate lyrics (LRCLIB or a web source) — a handful of matched distinctive phrases decides the case.

---

## 13. Corrupt & Mislabeled Containers

Some ".mp3" files are actually **video files (h264/mjpeg + AAC) saved with an `.mp3` extension**. Detect them with `ffprobe` (stream types) — mutagen/fpcalc failures are the usual first symptom.

- If the container holds a valid audio stream: extract and re-encode to a real MP3 (`ffmpeg -i in.mp3 -vn -c:a libmp3lame -b:a 256k out.mp3`), then run the normal verification pipeline on the result.
- If the audio is unsalvageable: quarantine with a "re-source" note.
- Watch for duplicates of the same broken file under different names.

---

## 14. Quarantine Policy — Failed / Unverified Files

**Rule: a file that fails verification never gets retagged, renamed, or given album art — it gets moved to `_Unverified\` (inside the folder being processed) with its reason logged.** Only files that pass ALL applicable checks stay in the main folder and enter the album banners. This keeps the library 100% trustworthy: if a file is in the main folder, it is verified.

**What lands in quarantine:**

| Failure | From |
|---|---|
| Fingerprint score < 0.90, or matched a different song (after the tie-check of §2) | §2 basic verification |
| Failed strict pass (title / album-linkage / duration mismatch) after manual review | §2 strict verification |
| Progressive-length score drop ≥ 0.15 → suspected remix/edit, not yet identified | §10 version check |
| No fingerprint match at any length (possible sped-up edit or obscure rip) | §10 version check |
| Whisper detects wrong language and the correct retag isn't decided yet | §11 language check |
| No usable identity at all (junk-only tags + no fingerprint match) — never guess | any step |
| Genuine duplicate (keep the higher-bitrate copy) | §7 collision handling |
| Corrupt/unreadable audio, or duration wildly off every known version | any step |

**Helper — add to any verification script** (call `quarantine(path, reason)` wherever the script currently just prints a FLAG/CHECK/ERROR line):

```python
import os, shutil, datetime

QUARANTINE = os.path.join(FOLDER, "_Unverified")

def quarantine(path, reason):
    os.makedirs(QUARANTINE, exist_ok=True)
    dest = os.path.join(QUARANTINE, os.path.basename(path))
    shutil.move(path, dest)
    with open(os.path.join(QUARANTINE, "REASONS.txt"), "a", encoding="utf-8") as log:
        log.write(f"{datetime.date.today()} | {os.path.basename(path)} | {reason}\n")
    print(f"QUARANTINED -> {os.path.basename(path)}  ({reason})")
```

**Workflow for quarantined files:**

1. Read `_Unverified\REASONS.txt` to see why each file was pulled.
2. Identify it properly — listen to it, re-run §10/§11/§12 with different windows, or search the duration + a lyric line.
3. Once identified: fix the tags per this document's rules (version in title, correct album/language banner), verify again, and move it back to the main folder.
4. If it turns out to be a corrupt or unwanted duplicate/edit — delete it (it's already excluded from the library, so nothing breaks).
5. Never let a file sit unverified in the **main** folder — undecided means quarantined.

---

## 15. Field-Tested Rules & Infrastructure Notes

Hard-won lessons from previous runs, distilled. Internalize these before every batch:

**Identity & verification**

1. **Fingerprint/text-search hits are leads, not verdicts.** Cross-check every match against the original filename and duration — a bulk pipeline that skips this silently corrupts the library with confidently wrong tags.
2. **A fingerprint top-hit contradicting the filename is a tie**, not proof of a mislabeled file — check the full candidate list, then break the tie by Whisper + duration. Genuine impostors do exist (completely different songs, cover-band recordings, tribute versions hiding under famous names) — but so do polluted AcoustID clusters on perfectly correct files.
3. **Duration + artist matching alone is not identification** — two different songs by the same artist can share a length; only the fingerprint (or Whisper) settles it.
4. Never strip version qualifiers, and never accept a store match whose title disagrees with a trusted source title.
5. Very obscure releases may genuinely have no art/lyrics in any database — verify the identity by vocals + duration, tag what you know, and accept the gap.

**API behavior**

6. **iTunes Search API rate-limits heavy sessions** (HTTP 403, empty body). MusicBrainz has no such limit — use it as the fallback and retry iTunes later (it gives better art + genre when it works).
7. **Deezer's API silently blocks non-browser requests** (returns empty `data` with a lying `total`, gated by a bot-check) — not a usable source for scripts.
8. Web-search the streaming stores directly when structured APIs return nothing; a found collection/album ID fed to the iTunes `lookup` endpoint yields exact canonical data.

**Scripting hygiene**

9. Long-running network scripts can hang past their `timeout=` (socket connect isn't always covered). Prefer small foreground chunks with an internal wall-clock budget; kill hung processes by their real OS PID.
10. After any bulk rename, verify with a **direct directory listing** — string-manipulation bugs (off-by-one truncation, wrong suffix stripping) are easy to introduce and easy to catch this way.
11. Normalize Unicode before comparing filenames (accents cause false duplicate detection).
12. Keep a per-batch record at the bottom of the working folder's notes: files in/out, albums produced, forensic catches, quarantine count, and open gaps — future runs depend on these lessons.
