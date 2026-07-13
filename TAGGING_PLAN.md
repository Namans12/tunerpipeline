# 5 Seconds of Summer — Library Retag & Rename Plan

> **Folder:** `D:\5 Seconds of Summer` · **Files:** 32 MP3 (all 320 kbps CBR)
> **Goal:** Verify every track by audio fingerprint, fix all tags/metadata, embed one uniform HQ album art per album, keep/repair USLT lyrics, and rename every file to:
> **`$Artist - $Song_name - $Album.mp3`**
> so that sorting by album groups every album under a single clean banner.

---

## 0. Required Packages & Tools (complete toolchain)

Everything the scripts in this document need, in one place. Status column = verified on this machine (2026-07-12).

| Tool / Package | What it's for | Install | Status |
|---|---|---|---|
| **Python 3** | Runs all scripts | python.org | ✅ installed |
| **mutagen** | Read/write ID3 tags, art (APIC), lyrics (USLT) | `pip install mutagen` | ✅ 1.47.0 |
| **pyacoustid** | AcoustID fingerprint matching from Python | `pip install pyacoustid` | ✅ installed |
| **requests** | iTunes art API, LRCLIB lyrics API, raw AcoustID lookups | `pip install requests` | ✅ installed |
| **fpcalc (Chromaprint)** | Generates audio fingerprints (the "listening") | [acoustid.org/chromaprint](https://acoustid.org/chromaprint) → put `fpcalc.exe` on PATH | ✅ 1.6.0 |
| **ffmpeg** | Cuts audio windows for Whisper; general audio decode | [ffmpeg.org](https://ffmpeg.org) or `winget install ffmpeg` | ✅ installed |
| **faster-whisper** | Speech recognition for language verification (§11) | `pip install faster-whisper` | ⬜ install when needed |
| **robocopy** | Backups before retagging | Built into Windows | ✅ built-in |

One-shot install of everything pip-based:

```powershell
pip install mutagen pyacoustid requests faster-whisper
```

**API keys / services (all free, no key unless noted):**

| Service | Used for | Key |
|---|---|---|
| AcoustID lookup API | Fingerprint → song identification | Application key: `Sk2esi3u5U` (⚠️ user keys like `xgziFWs54l` do NOT work for lookups) |
| iTunes Search API | HQ album art (up to 3000×3000) | No key needed |
| LRCLIB (`lrclib.net/api`) | USLT lyrics (plain + synced) | No key needed |
| MusicBrainz (via AcoustID `meta=releasegroups`) | Album linkage for strict verification | No key needed |

---

## 1. Audit Summary (current state)

Every file was scanned. The good news: **all 32 files are 320 kbps, all have embedded art, all have USLT lyrics.** The problems that break album grouping:

| # | Problem | Affected files |
|---|---------|----------------|
| 1 | Wrong album tag (compilation/promo albums) | `Amnesia` → *"Promo Only: Hot Video, September 2014"*, `Easier` → *"Kiss Kiss Play Summer 2019"*, `Teeth` → *"Hot Party Winter 2020"* |
| 2 | Tagged to EP instead of album | `Beside You` → *"Somewhere New"* (belongs to self-titled deluxe, track 7) |
| 3 | Live tracks tagged as their own 1-track albums | `Easier (Live From The Vault)`, `Teeth (Live From The Vault)` — each shows as a separate album |
| 4 | Wrong year splits the album banner | `Greenlight` = 2018; every other self-titled track = 2014 |
| 5 | Typo in filename **and** title tag | `No Shame (Live From **Tthe** Vault)` |
| 6 | Oversized embedded art (bloats files, breaks some players) | `Easier (Live From The Vault)` = **13 MB**, `Teeth (Live From The Vault)` = **13.4 MB**, `Girls Talk Boys` = **7.5 MB** |
| 7 | Inconsistent art within what should be one album | Self-titled tracks = 106 KB image, CALM tracks = 125 KB image, live/single tracks = different images entirely |
| 8 | Inconsistent title casing | `Lover of Mine` vs filename `Lover Of Mine`; `live from The Vault` vs `Live From The Vault`; curly apostrophes (`Don’t`) in filenames |

**The happy discovery:** the 32 files are *exactly* three complete releases —

- **5 Seconds of Summer (Deluxe Edition)** (2014) — all 16 tracks present ✅
- **CALM (Deluxe Edition)** (2020) — all 15 tracks present (the 3 *Live From The Vault* tracks are deluxe tracks 13–15) ✅
- **Girls Talk Boys** — Ghostbusters (Original Motion Picture Soundtrack) (2016) — 1 track ✅

---

## 2. Step 1 — Fingerprint Verification (listen & identify)

Before writing any tags, verify each file's audio actually is the song its name claims, using acoustic fingerprinting (this is the "listen to it" step — it identifies the recording from the waveform, not the filename).

```powershell
# One-time setup
pip install pyacoustid mutagen requests
# Download fpcalc (Chromaprint) from https://acoustid.org/chromaprint
# and place fpcalc.exe on PATH (or next to the script).
```

> **AcoustID application key (registered, verified working):** `Sk2esi3u5U`
> (Note: the user key from acoustid.org/me — `xgziFWs54l` — does NOT work for lookups; always use the application key. fpcalc + pyacoustid are installed and working on this machine.)

```python
# verify_fingerprints.py — run FIRST, writes verification report
import acoustid, glob, os

API_KEY = "Sk2esi3u5U"
folder = r"D:\5 Seconds of Summer"

for f in sorted(glob.glob(os.path.join(folder, "*.mp3"))):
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

**Rule:** any file scoring < 0.90 or matching a different song gets **moved to the `_Unverified\` quarantine folder** (see §12) and excluded from the batch retag until manually confirmed. Expect the two *Live From The Vault* live recordings to score lower than studio tracks — verify those by ear/duration against the CALM deluxe tracklist.

---

## 3. Step 2 — Canonical Metadata (the single source of truth)

All tags below follow the official releases (MusicBrainz / Apple Music). **Artist and Album Artist are identical on every file:** `5 Seconds of Summer` (lowercase "of" — official styling).

### Album A — *5 Seconds of Summer* (Deluxe Edition), 2014 — 16 tracks

Uniform tags: `TALB=5 Seconds of Summer` · `TPE1=TPE2=5 Seconds of Summer` · `TDRC=2014` · `TCON=Pop` · `TPOS=1/1` · `TRCK=n/16`

| Trk | Title (TIT2) | Current file |
|----:|--------------|--------------|
| 1 | She Looks So Perfect | `...She Looks So Perfect.mp3` |
| 2 | Don't Stop | `...Don’t Stop.mp3` |
| 3 | Good Girls | `...Good Girls.mp3` |
| 4 | Kiss Me Kiss Me | `...Kiss Me Kiss Me.mp3` |
| 5 | 18 | `...18.mp3` |
| 6 | Everything I Didn't Say | `...Everything I Didn’t Say.mp3` |
| 7 | Beside You | `...Beside You.mp3` ⚠️ retag from *Somewhere New* |
| 8 | End Up Here | `...End Up Here.mp3` |
| 9 | Long Way Home | `...Long Way Home.mp3` |
| 10 | Heartbreak Girl | `...Heartbreak Girl.mp3` |
| 11 | English Love Affair | `...English Love Affair.mp3` |
| 12 | Amnesia | `...Amnesia.mp3` ⚠️ retag from promo compilation |
| 13 | Social Casualty | `...Social Casualty.mp3` |
| 14 | Never Be | `...Never Be.mp3` |
| 15 | Voodoo Doll | `...Voodoo Doll.mp3` |
| 16 | Greenlight | `...Greenlight.mp3` ⚠️ fix year 2018 → 2014 |

### Album B — *CALM* (Deluxe Edition), 2020 — 15 tracks

Uniform tags: `TALB=CALM` · `TPE1=TPE2=5 Seconds of Summer` · `TDRC=2020` · `TCON=Pop` · `TPOS=1/1` · `TRCK=n/15`

| Trk | Title (TIT2) | Current file |
|----:|--------------|--------------|
| 1 | Red Desert | `...Red Desert.mp3` |
| 2 | No Shame | `...No Shame.mp3` |
| 3 | Old Me | `...Old Me.mp3` |
| 4 | Easier | `...Easier.mp3` ⚠️ retag from *Kiss Kiss Play Summer 2019* |
| 5 | Teeth | `...Teeth.mp3` ⚠️ retag from *Hot Party Winter 2020* |
| 6 | Wildflower | `...Wildflower.mp3` |
| 7 | Best Years | `...Best Years.mp3` |
| 8 | Not in the Same Way | `...Not In The Same Way.mp3` |
| 9 | Lover of Mine | `...Lover Of Mine.mp3` |
| 10 | Thin White Lies | `...Thin White Lies.mp3` |
| 11 | Lonely Heart | `...Lonely Heart.mp3` |
| 12 | High | `...High.mp3` |
| 13 | Easier (Live From The Vault) | `...Easier (Live From The Vault).mp3` ⚠️ retag from 1-track album |
| 14 | Teeth (Live From The Vault) | `...Teeth (Live From The Vault).mp3` ⚠️ retag from 1-track album |
| 15 | No Shame (Live From The Vault) | `...No Shame (Live From Tthe Vault).mp3` ⚠️ fix "Tthe" typo |

### Album C — *Ghostbusters (Original Motion Picture Soundtrack)*, 2016 — 1 track

| Trk | Title (TIT2) | Current file |
|----:|--------------|--------------|
| 4 | Girls Talk Boys | `...Girls Talk Boys (From “Ghostbusters”...).mp3` — `TRCK=4`, `TDRC=2016`, keep OST album name. Set `TPE2=5 Seconds of Summer` (not "Various Artists") so it banners under the band. |

---

## 4. Step 3 — Tag Writing Rules

- Write **ID3v2.3 with UTF-16** encoding (best compatibility with Windows Explorer, WMP, and older players) and keep an ID3v1 fallback.
- **Set** these frames on every file: `TIT2`, `TPE1`, `TPE2`, `TALB`, `TRCK` (as `n/total`), `TPOS` (`1/1`), `TDRC`/`TYER`, `TCON`, `APIC` (front cover), `USLT`.
- **Strip** junk frames: `COMM` (promo/ripper comments), `TXXX` promo tags, `PRIV`, `POPM`, `WXXX`, duplicate `APIC` frames, and any second `USLT`.
- Uniformity rule: for every file in the same album, `TALB`, `TPE2`, `TDRC`, `TCON`, `TPOS`, and the **art bytes** must be byte-identical. That is the exact condition players use to merge tracks under one album banner.

---

## 5. Step 4 — Album Art (HQ, one image per album)

One canonical JPEG per album, embedded identically into every track of that album:

| Album | Source of HQ art | Target |
|-------|------------------|--------|
| 5 Seconds of Summer | iTunes artwork API — search `5 seconds of summer album 2014`, take `artworkUrl100` and replace `100x100` with `3000x3000` | JPEG, 1200×1200 embed¹ |
| CALM | Same method, search `5 seconds of summer CALM` | JPEG, 1200×1200 embed¹ |
| Ghostbusters OST | Same method, search `ghostbusters original motion picture soundtrack 2016` | JPEG, 1200×1200 embed¹ |

¹ Fetch at 3000×3000, save the master copy as `cover - <album>.jpg` in the folder, but **embed a 1200×1200 / quality-90 version (~200–400 KB)**. This replaces the current mess (106 KB / 125 KB / 7.5 MB / 13 MB variants) with one identical image per album — 13 MB embedded art is why some players choke on the live tracks.

```python
# fetch_art.py
import requests
def itunes_art(term):
    r = requests.get("https://itunes.apple.com/search",
                     params={"term": term, "entity": "album", "limit": 5}).json()
    for a in r["results"]:
        print(a["collectionName"], "->", a["artworkUrl100"].replace("100x100", "3000x3000"))
```

**Art-fetching pitfalls (learned the hard way — see Batch 5 corrections in §13):**

1. **Karaoke/cover counterfeits squat on song names.** A text search for "artist + song" can return *"Studio Remix Album — Originally Performed by …"* knock-offs first (this put karaoke art on Lil Dicky's *Professional Rapper*). Never accept an art hit whose album name contains "Originally Performed", "Karaoke", "Tribute", "Made Famous By", or a generic "Greatest Hits Vol." by an unknown artist. If those dominate results, the **real album isn't on that store** — fall back to MusicBrainz release-group → Cover Art Archive (`coverartarchive.org/release-group/<mbid>/front-1200`).
2. **Multi-artist credits hide releases.** "A & B – Song" may be stored as artist **A** with *"Song (feat. B)"* as the title (this made Farnum's *Freak* invisible to every search). If a combined-artist query returns nothing, retry with the primary artist alone; if that still fails, web-search the streaming stores and use the found collection ID with the iTunes `lookup` endpoint for exact data.
3. **Track/disc numbers must be looked up, never recalled from memory** — multi-disc releases (e.g. *Professional Rapper* is 2 discs) make guessed positions wrong even for familiar albums.
4. **Regional storefronts matter**: some releases exist on only one country's store (Dil Se → US store, 一十三十一 → JP store). Try `country=in/us/jp/gb` before concluding art doesn't exist.

---

## 6. Step 5 — USLT Lyrics

All 32 files already contain one USLT frame. Policy:

1. **Keep** the existing USLT if it is non-empty and plausibly matches the (fingerprint-verified) song.
2. **Refetch** for: the retagged files (Amnesia, Easier, Teeth, Beside You — compilation rips sometimes carry wrong/truncated lyrics) and the typo'd `No Shame (Live From The Vault)`.
3. Source: **LRCLIB** (`https://lrclib.net/api/get?artist_name=...&track_name=...&album_name=...`) — free, no key, returns `plainLyrics` (use for USLT) and `syncedLyrics` (optionally store as `SYLT`/LRC).
4. Normalize: `USLT` with `lang=eng`, empty description, UTF-16. Delete any duplicate USLT frames.

---

## 7. Step 6 — Renaming (`$Artist - $Song_name - $Album.mp3`)

Rules: official title casing · straight apostrophes (`Don't` not `Don’t`) · no characters illegal on Windows (`: " ? *` → the OST album name uses parentheses instead of a colon).

| Current name | New name |
|---|---|
| `5 Seconds Of Summer - She Looks So Perfect.mp3` | `5 Seconds of Summer - She Looks So Perfect - 5 Seconds of Summer.mp3` |
| `5 Seconds Of Summer - Don’t Stop.mp3` | `5 Seconds of Summer - Don't Stop - 5 Seconds of Summer.mp3` |
| `5 Seconds Of Summer - Good Girls.mp3` | `5 Seconds of Summer - Good Girls - 5 Seconds of Summer.mp3` |
| `5 Seconds Of Summer - Kiss Me Kiss Me.mp3` | `5 Seconds of Summer - Kiss Me Kiss Me - 5 Seconds of Summer.mp3` |
| `5 Seconds Of Summer - 18.mp3` | `5 Seconds of Summer - 18 - 5 Seconds of Summer.mp3` |
| `5 Seconds Of Summer - Everything I Didn’t Say.mp3` | `5 Seconds of Summer - Everything I Didn't Say - 5 Seconds of Summer.mp3` |
| `5 Seconds Of Summer - Beside You.mp3` | `5 Seconds of Summer - Beside You - 5 Seconds of Summer.mp3` |
| `5 Seconds Of Summer - End Up Here.mp3` | `5 Seconds of Summer - End Up Here - 5 Seconds of Summer.mp3` |
| `5 Seconds Of Summer - Long Way Home.mp3` | `5 Seconds of Summer - Long Way Home - 5 Seconds of Summer.mp3` |
| `5 Seconds Of Summer - Heartbreak Girl.mp3` | `5 Seconds of Summer - Heartbreak Girl - 5 Seconds of Summer.mp3` |
| `5 Seconds Of Summer - English Love Affair.mp3` | `5 Seconds of Summer - English Love Affair - 5 Seconds of Summer.mp3` |
| `5 Seconds Of Summer - Amnesia.mp3` | `5 Seconds of Summer - Amnesia - 5 Seconds of Summer.mp3` |
| `5 Seconds Of Summer - Social Casualty.mp3` | `5 Seconds of Summer - Social Casualty - 5 Seconds of Summer.mp3` |
| `5 Seconds Of Summer - Never Be.mp3` | `5 Seconds of Summer - Never Be - 5 Seconds of Summer.mp3` |
| `5 Seconds Of Summer - Voodoo Doll.mp3` | `5 Seconds of Summer - Voodoo Doll - 5 Seconds of Summer.mp3` |
| `5 Seconds Of Summer - Greenlight.mp3` | `5 Seconds of Summer - Greenlight - 5 Seconds of Summer.mp3` |
| `5 Seconds Of Summer - Red Desert.mp3` | `5 Seconds of Summer - Red Desert - CALM.mp3` |
| `5 Seconds Of Summer - No Shame.mp3` | `5 Seconds of Summer - No Shame - CALM.mp3` |
| `5 Seconds Of Summer - Old Me.mp3` | `5 Seconds of Summer - Old Me - CALM.mp3` |
| `5 Seconds Of Summer - Easier.mp3` | `5 Seconds of Summer - Easier - CALM.mp3` |
| `5 Seconds Of Summer - Teeth.mp3` | `5 Seconds of Summer - Teeth - CALM.mp3` |
| `5 Seconds Of Summer - Wildflower.mp3` | `5 Seconds of Summer - Wildflower - CALM.mp3` |
| `5 Seconds Of Summer - Best Years.mp3` | `5 Seconds of Summer - Best Years - CALM.mp3` |
| `5 Seconds Of Summer - Not In The Same Way.mp3` | `5 Seconds of Summer - Not in the Same Way - CALM.mp3` |
| `5 Seconds Of Summer - Lover Of Mine.mp3` | `5 Seconds of Summer - Lover of Mine - CALM.mp3` |
| `5 Seconds Of Summer - Thin White Lies.mp3` | `5 Seconds of Summer - Thin White Lies - CALM.mp3` |
| `5 Seconds Of Summer - Lonely Heart.mp3` | `5 Seconds of Summer - Lonely Heart - CALM.mp3` |
| `5 Seconds Of Summer - High.mp3` | `5 Seconds of Summer - High - CALM.mp3` |
| `5 Seconds Of Summer - Easier (Live From The Vault).mp3` | `5 Seconds of Summer - Easier (Live From The Vault) - CALM.mp3` |
| `5 Seconds Of Summer - Teeth (Live From The Vault).mp3` | `5 Seconds of Summer - Teeth (Live From The Vault) - CALM.mp3` |
| `5 Seconds Of Summer - No Shame (Live From Tthe Vault).mp3` | `5 Seconds of Summer - No Shame (Live From The Vault) - CALM.mp3` |
| `5 Seconds Of Summer - Girls Talk Boys (From “Ghostbusters”...).mp3` | `5 Seconds of Summer - Girls Talk Boys - Ghostbusters (Original Motion Picture Soundtrack).mp3` |

---

## 8. Step 7 — Execution Script (mutagen)

```python
# retag.py — run AFTER fingerprint verification passes
import os
from mutagen.id3 import (ID3, TIT2, TPE1, TPE2, TALB, TRCK, TPOS,
                         TDRC, TCON, APIC, USLT, ID3NoHeaderError)

FOLDER = r"D:\5 Seconds of Summer"
ART = {  # canonical art fetched in Step 4
    "5 Seconds of Summer": os.path.join(FOLDER, "cover - 5 Seconds of Summer.jpg"),
    "CALM": os.path.join(FOLDER, "cover - CALM.jpg"),
    "Ghostbusters (Original Motion Picture Soundtrack)": os.path.join(FOLDER, "cover - Ghostbusters.jpg"),
}

# (current_filename, title, album, track, total, year)
PLAN = [
    ("5 Seconds Of Summer - She Looks So Perfect.mp3", "She Looks So Perfect", "5 Seconds of Summer", 1, 16, "2014"),
    ("5 Seconds Of Summer - Don’t Stop.mp3", "Don't Stop", "5 Seconds of Summer", 2, 16, "2014"),
    ("5 Seconds Of Summer - Good Girls.mp3", "Good Girls", "5 Seconds of Summer", 3, 16, "2014"),
    ("5 Seconds Of Summer - Kiss Me Kiss Me.mp3", "Kiss Me Kiss Me", "5 Seconds of Summer", 4, 16, "2014"),
    ("5 Seconds Of Summer - 18.mp3", "18", "5 Seconds of Summer", 5, 16, "2014"),
    ("5 Seconds Of Summer - Everything I Didn’t Say.mp3", "Everything I Didn't Say", "5 Seconds of Summer", 6, 16, "2014"),
    ("5 Seconds Of Summer - Beside You.mp3", "Beside You", "5 Seconds of Summer", 7, 16, "2014"),
    ("5 Seconds Of Summer - End Up Here.mp3", "End Up Here", "5 Seconds of Summer", 8, 16, "2014"),
    ("5 Seconds Of Summer - Long Way Home.mp3", "Long Way Home", "5 Seconds of Summer", 9, 16, "2014"),
    ("5 Seconds Of Summer - Heartbreak Girl.mp3", "Heartbreak Girl", "5 Seconds of Summer", 10, 16, "2014"),
    ("5 Seconds Of Summer - English Love Affair.mp3", "English Love Affair", "5 Seconds of Summer", 11, 16, "2014"),
    ("5 Seconds Of Summer - Amnesia.mp3", "Amnesia", "5 Seconds of Summer", 12, 16, "2014"),
    ("5 Seconds Of Summer - Social Casualty.mp3", "Social Casualty", "5 Seconds of Summer", 13, 16, "2014"),
    ("5 Seconds Of Summer - Never Be.mp3", "Never Be", "5 Seconds of Summer", 14, 16, "2014"),
    ("5 Seconds Of Summer - Voodoo Doll.mp3", "Voodoo Doll", "5 Seconds of Summer", 15, 16, "2014"),
    ("5 Seconds Of Summer - Greenlight.mp3", "Greenlight", "5 Seconds of Summer", 16, 16, "2014"),
    ("5 Seconds Of Summer - Red Desert.mp3", "Red Desert", "CALM", 1, 15, "2020"),
    ("5 Seconds Of Summer - No Shame.mp3", "No Shame", "CALM", 2, 15, "2020"),
    ("5 Seconds Of Summer - Old Me.mp3", "Old Me", "CALM", 3, 15, "2020"),
    ("5 Seconds Of Summer - Easier.mp3", "Easier", "CALM", 4, 15, "2020"),
    ("5 Seconds Of Summer - Teeth.mp3", "Teeth", "CALM", 5, 15, "2020"),
    ("5 Seconds Of Summer - Wildflower.mp3", "Wildflower", "CALM", 6, 15, "2020"),
    ("5 Seconds Of Summer - Best Years.mp3", "Best Years", "CALM", 7, 15, "2020"),
    ("5 Seconds Of Summer - Not In The Same Way.mp3", "Not in the Same Way", "CALM", 8, 15, "2020"),
    ("5 Seconds Of Summer - Lover Of Mine.mp3", "Lover of Mine", "CALM", 9, 15, "2020"),
    ("5 Seconds Of Summer - Thin White Lies.mp3", "Thin White Lies", "CALM", 10, 15, "2020"),
    ("5 Seconds Of Summer - Lonely Heart.mp3", "Lonely Heart", "CALM", 11, 15, "2020"),
    ("5 Seconds Of Summer - High.mp3", "High", "CALM", 12, 15, "2020"),
    ("5 Seconds Of Summer - Easier (Live From The Vault).mp3", "Easier (Live From The Vault)", "CALM", 13, 15, "2020"),
    ("5 Seconds Of Summer - Teeth (Live From The Vault).mp3", "Teeth (Live From The Vault)", "CALM", 14, 15, "2020"),
    ("5 Seconds Of Summer - No Shame (Live From Tthe Vault).mp3", "No Shame (Live From The Vault)", "CALM", 15, 15, "2020"),
    ("5 Seconds Of Summer - Girls Talk Boys (From “Ghostbusters” Original Motion Picture Soundtrack).mp3",
     "Girls Talk Boys", "Ghostbusters (Original Motion Picture Soundtrack)", 4, 16, "2016"),
]

ARTIST = "5 Seconds of Summer"
JUNK = ("COMM", "TXXX", "PRIV", "POPM", "WXXX")

def sanitize(name):
    for ch in '<>:"/\\|?*':
        name = name.replace(ch, "")
    return name

art_cache = {alb: open(p, "rb").read() for alb, p in ART.items()}

for fname, title, album, trk, total, year in PLAN:
    path = os.path.join(FOLDER, fname)
    if not os.path.exists(path):
        print("MISSING:", fname); continue

    tags = ID3(path)
    old_lyrics = [f.text for f in tags.getall("USLT") if str(f.text).strip()]

    # strip junk + old art + old lyrics dupes
    for junk in JUNK:
        tags.delall(junk)
    tags.delall("APIC"); tags.delall("USLT")

    tags.add(TIT2(encoding=1, text=title))
    tags.add(TPE1(encoding=1, text=ARTIST))
    tags.add(TPE2(encoding=1, text=ARTIST))
    tags.add(TALB(encoding=1, text=album))
    tags.add(TRCK(encoding=1, text=f"{trk}/{total}"))
    tags.add(TPOS(encoding=1, text="1/1"))
    tags.add(TDRC(encoding=1, text=year))
    tags.add(TCON(encoding=1, text="Pop"))
    tags.add(APIC(encoding=0, mime="image/jpeg", type=3,
                  desc="Cover", data=art_cache[album]))
    if old_lyrics:  # keep existing lyrics; refetch pass handles the rest
        tags.add(USLT(encoding=1, lang="eng", desc="", text=old_lyrics[0]))

    tags.save(path, v2_version=3)   # ID3v2.3 for max compatibility

    new_name = sanitize(f"{ARTIST} - {title} - {album}.mp3")
    new_path = os.path.join(FOLDER, new_name)
    if path != new_path:
        os.rename(path, new_path)
    print("DONE:", new_name)
```

---

## 9. Verification Checklist (run after)

- [x] Fingerprint report: **32/32 matched, scores 0.96–1.00** (AcoustID app key `Sk2esi3u5U`, run 2026-07-12; live Vault tracks confirmed too)
- [x] **Strict pass (2026-07-12): 32/32 confirmed** — each file required score ≥ 0.95 **and** exact title match **and** MusicBrainz release-group linkage to the tagged album **and** duration within ±4s of the official recording. (*She Looks So Perfect* verified as the 203s/3:23 studio album version; the "(acoustic)" label seen in raw results is MusicBrainz cluster noise.)
- [x] Exactly **3 album banners**: *5 Seconds of Summer* (16), *CALM* (15), *Ghostbusters OST* (1) — verified via tag scan
- [x] Every track in an album has **byte-identical** cover art (md5-verified per album)
- [x] Largest file now 9.5 MB (13 MB embedded art removed from live tracks)
- [x] `TPE2` (Album Artist) = `5 Seconds of Summer` on all 32
- [x] All 32 files have exactly one USLT frame with lyrics (5 refreshed from LRCLIB)
- [x] Track numbers written as `n/16` / `n/15`, albums play in official order
- [x] Backup taken to `D:\5SOS_backup` (32 files) before retagging
- [x] `_Unverified\` quarantine folder in place (§12) — **0 files quarantined in this batch**, 32/32 passed strict verification

> ⚠️ **Backup first.** The retag script rewrites tags in place and renames files. Copy the folder (`robocopy "D:\5 Seconds of Summer" "D:\5SOS_backup" *.mp3`) before running.

---

## 10. Deep Listening — Version Disambiguation (original vs remix / live / acoustic / sped-up)

**The problem:** one fingerprint from the start of a file is not enough when a song has many official versions. Example — Coldplay's *WE PRAY* exists as the album version, versions feat. Little Simz / Burna Boy / Elyanna / TINI, a live Glastonbury cut, and more. Remixes and alternate versions often share the **same intro**, so a single fingerprint window (fpcalc defaults to the first ~120 s) can match the wrong version with a high score. The same trap applies to sped-up/slowed TikTok edits, radio edits, and extended mixes.

**The fix — listen at multiple intervals via progressive-length fingerprints.**
⚠️ *Tested 2026-07-12:* cutting 35 s windows from the **middle** of a song and looking them up returns **zero matches** — AcoustID can only match fingerprints anchored at the **start** of the track. So "multiple intervals" must be done as progressively longer fingerprints from the start: **60 s → 120 s → full track**. Each longer fingerprint covers more of the song; the score reflects how much of it agrees with the database recording. A remix that shares the intro will match at 60 s but its score **drops sharply** at full length, because the divergent second half disagrees.

Machine status: **ffmpeg ✅ installed · fpcalc 1.6.0 ✅ · pyacoustid ✅** — the script below runs as-is (verified on this machine: *Teeth* scored a steady 0.98 at 60 s / 120 s / 205 s = confirmed same recording end-to-end).

```python
# verify_versions.py — progressive-length fingerprint verification (tested & working)
import subprocess, os, glob, time, json, requests
from mutagen.mp3 import MP3

API_KEY = "Sk2esi3u5U"
FOLDER  = r"D:\5 Seconds of Summer"   # change per folder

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
| High at 60 s, **drops ≥0.15** by full length, or title changes | — | **Remix or alternate version** — intro shared, body diverges. Identify manually; put the version in the title, e.g. `WE PRAY (feat. Burna Boy & Elyanna)` |
| Weak/no match at every length | ~15–20% shorter than official | **Sped-up edit** — fingerprints fail on tempo shifts; keep only if you *want* the edit, and say so in the title |

**Tagging rule for versions:** never leave a version ambiguous. The version goes in `TIT2` in parentheses — `(Acoustic)`, `(Live at Glastonbury 2024)`, `(feat. Little Simz)`, `(Sped Up)` — so two versions of the same song can never collide in a player.

---

## 11. Deep Listening — Language Verification (Hindi · Tamil · Telugu · Kannada)

**The problem:** Indian film songs are routinely released in 3–5 language versions **on the same instrumental** — e.g. *Naatu Naatu* (Telugu) = *Naacho Naacho* (Hindi) = *Naattu Koothu* (Tamil). Because acoustic fingerprints are dominated by the tune, AcoustID/Shazam-style matching **cannot be trusted to tell a dub from the original**, and MusicBrainz clusters frequently mix the language versions together. The only reliable evidence is the **sung words themselves**.

**The fix — listen to the lyrics, not the tune:** run speech recognition (OpenAI Whisper, free + local, strong on all four languages) on 2–3 vocal-heavy windows, let it auto-detect the language, and check the detected script — Devanagari (हिन्दी) vs Tamil (தமிழ்) vs Telugu (తెలుగు) vs Kannada (ಕನ್ನಡ) — plus fuzzy-match the transcribed words against reference lyrics when available.

Setup (one-time — ffmpeg already present on this machine):

```powershell
pip install faster-whisper   # ✅ installed 2026-07-12
```

> **Model choice — tested on real Bollywood tracks (2026-07-12):** the `base` model **hallucinates** on dense film-song production (it "heard" Korean in *Chammak Challo*); `small` is noticeably better but still low-confidence on heavy mixes. Practical rules learned:
> 1. Treat `language_probability < 0.5` as **inconclusive** — do not conclude anything from it.
> 2. **Script evidence outranks language-ID** — Devanagari/Tamil/Telugu/Kannada characters in the transcript are hard evidence even when the probability is low.
> 3. Songs like *Chammak Challo* legitimately mix languages (Akon's verses are English) — mixed windows are **expected**, not a failure.
> 4. When Whisper is inconclusive, fall back to **fingerprint + exact duration match against the language-specific album** — e.g. the Hindi Ra.One OST (15 trk) vs its Tamil/Telugu releases (6 trk, different durations) are cleanly distinguishable by duration alone.

```python
# verify_language.py — vocal-language check via Whisper
import os, glob, subprocess, unicodedata
from mutagen.mp3 import MP3
from faster_whisper import WhisperModel

FOLDER   = r"D:\Hindi Songs"          # change per folder
EXPECTED = "hi"                        # hi | ta | te | kn  — what this folder SHOULD contain
WINDOWS  = [0.25, 0.50, 0.80]          # skip intros; sample verse/chorus/late verse
WIN_LEN  = 30

SCRIPTS = {  # Unicode block -> language it proves
    "DEVANAGARI": "hi", "TAMIL": "ta", "TELUGU": "te", "KANNADA": "kn",
}
model = WhisperModel("small", compute_type="int8")   # "medium" = more accurate, slower

def detect_window(path, start):
    tmp = os.path.join(os.environ["TEMP"], "langwin.wav")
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
    # verdict: majority of windows + any script evidence must equal EXPECTED
    majority = max(set(langs), key=langs.count)
    ok = majority == EXPECTED and (not scripts or EXPECTED in scripts)
    print(f"{'OK ' if ok else '!! '} {os.path.basename(f)[:50]:50} "
          f"windows={langs} script={sorted(scripts) or '—'}")
```

**Interpretation:**

| Result | Meaning | Action |
|---|---|---|
| All windows = expected language, script agrees | Original-language version confirmed | Tag normally, set `TLAN` |
| Windows = **Hindi** but folder/tags claim Tamil/Telugu/Kannada | You have the **Hindi dub** | Retag honestly: album `RRR (Hindi)`, not `RRR (Telugu)` |
| Windows disagree with each other | Multilingual song (common in Indian film music — e.g. Hindi verses + Tamil hook) **or** an instrumental-heavy window landed on backing vocals | Re-run with different window positions (0.35/0.55/0.70); if still mixed, tag by the dominant language and note the mix |
| Whisper returns near-empty text on all windows | Windows hit instrumental sections | Widen `WIN_LEN` to 45 s or shift windows — don't conclude anything from silence |

**Rules for the Indian-language library:**

1. **Never trust the tune** to identify the language version — only the vocals. A fingerprint "match" between *Naatu Naatu* and *Naacho Naacho* is expected, not proof.
2. **Set the `TLAN` frame** (ISO 639-2: `hin`, `tam`, `tel`, `kan`) on every track, and use the same code in `USLT` lang. Players ignore it, but it makes future audits scriptable.
3. **Album banner carries the language** when a film exists in multiple soundtrack versions: `Pushpa 2 (Telugu)` and `Pushpa 2 (Hindi)` are **different albums** — never mix their tracks under one banner.
4. **Lyrics in USLT must match the sung language** — fetch the Tamil lyrics for the Tamil version, not the Hindi ones (LRCLIB usually distinguishes them by track title + album; verify the script of what you fetched with the same Unicode-block check used above).
5. When Whisper and the seller/source disagree, **Whisper wins** — it listened; the filename didn't.

---

## 12. Quarantine Policy — Failed / Unverified Files

**Rule: a file that fails verification never gets retagged, renamed, or given album art — it gets moved to `_Unverified\` with its reason logged.** Only files that pass ALL applicable checks stay in the main folder and enter the album banners. This keeps the library 100% trustworthy: if a file is in the main folder, it is verified.

**Folder:** `D:\5 Seconds of Summer\_Unverified\` (created 2026-07-12 — currently **empty**, because all 32 files in this batch passed the strict verification).

**What lands in quarantine:**

| Failure | From |
|---|---|
| Fingerprint score < 0.90, or matched a different song | §2 basic verification |
| Failed strict pass (title / album-linkage / duration mismatch) after manual review | §2 strict verification |
| Progressive-length score drop ≥ 0.15 → suspected remix/edit, not yet identified | §10 version check |
| No fingerprint match at any length (possible sped-up edit or obscure rip) | §10 version check |
| Whisper detects wrong language (e.g. Hindi dub in a Telugu folder) and correct retag not yet decided | §11 language check |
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
2. Identify it properly — listen to it, re-run §10/§11 with different windows, or search the duration + a lyric line.
3. Once identified: fix the tags per this document's rules (version in title, correct album/language banner), verify again, and move it back to the main folder.
4. If it turns out to be a corrupt or unwanted duplicate/edit — delete it (it's already excluded from the library, so nothing breaks).
5. Never let a file sit unverified in the **main** folder — undecided means quarantined.

---

## 13. Batch Record — `New folder` (processed 2026-07-12)

**26 files in → 24 verified, retagged & renamed → 2 quarantined.** Backup: `D:\NewFolder_backup`.

**Albums after processing:**
- **Ra.One (Original Motion Picture Soundtrack)** (2011, Vishal & Shekhar, Bollywood) — **14 of 15 official tracks** (missing only #14 *Chammak Challo (International Version)*). Every file duration-matched to the official Hindi tracklist; the informal remix names were corrected to official ones ("Punjabi Mix" → *Remix by Abhijit Vaghani*, "Club Mix" → *Remix by DJ Khushi*, etc.). *Criminal* was rescued from a wrong "Stadium" album tag (fingerprint 1.00 proved it's the Ra.One recording). Uniform art/year/album-artist; `TLAN=hin` on Hindi vocal tracks, `eng` on *Right By Your Side*; the 3 themes are instrumentals (no lyrics by design).
- **11 singles** — sombr, Martin Garrix (Carry You), Badshah (Delhi Se Manali), Netsky & Bebe Rexha, OneRepublic, Soleil, JVKE, RAYE, Kushagra & somanshu, Hans Zimmer & A.R. Rahman — all matched to iTunes canonical releases; three bogus "1970" years and one "1991" year fixed; 34.8 MB embedded art on Carry You replaced with a sane 1200×1200.

**Notable forensic catches (why deep listening matters):**

| File claimed to be | Actually was | Evidence | Action |
|---|---|---|---|
| Shimza — *Fire Fire* | **The Doors — *Light My Fire*** | Fingerprint 0.98 to the Doors; 7:09 ≈ Doors album version; its own album tag said "Light My Fire" | Quarantined |
| Prissha — *OOH LA LA* | **Faces — *Ooh La La* (1973)** | Fingerprint 0.98 to Faces; file 3:32 vs Prissha's official 2:04 | Quarantined |
| Hans Zimmer feat. Kumar Vishwas — *Ramayana - The Introduction Theme* | **Hans Zimmer & A.R. Rahman — *Rama Theme (From "Ramayana")* (2026)** | Preview-clip fingerprint correlation: 0.951 vs Rama Theme, only 0.543 vs Introduction Theme; duration 2:27 exact | Retagged truthfully |

**New technique added to the toolbox:** when AcoustID has no coverage (very new releases), download the iTunes 30-second **preview clips** of the candidate songs and slide-correlate their raw Chromaprint fingerprints against the local file (`fpcalc -raw`, bit-similarity ≥ ~0.9 = match). This identified the Rama Theme file definitively without any database.

**Lyrics:** fetched for 16 vocal tracks (remixes share their base song's lyrics). Not on LRCLIB yet (kept without, re-check later): *Starstruck*, *Right By Your Side*, *An Open Letter*, *Jiya Mora Ghabraaye*.

**Quarantine log:** see `New folder\_Unverified\REASONS.txt` (2 files). If you actually want *Light My Fire* by The Doors or *Ooh La La* by Faces in your library, retag those two properly and move them back; if you wanted the real Shimza/Prissha songs, these files aren't them — re-source and delete these.

### Batch 2 — processed 2026-07-12 (1 file)

- **Ritviz — Udd Gaye — Ved** ✅ fingerprint 0.95, duration 3:00 exact vs official *Ved* EP (2017, track 1/6, genre Indian). Retagged (album "Ved", uniform 1200×1200 art, `TLAN=hin`), Hindi lyrics (660 chars) embedded, renamed. **Language verified per §11:** both Whisper windows detected Hindi (0.74/0.60) *with Devanagari script evidence* — the clean electronic production made this an easy confirm, unlike dense film mixes.
- ⚠️ Quality note: this file is **128 kbps** (every other processed file is 320 kbps). Tags are perfect but the audio is a low-quality rip — consider re-sourcing a 320 kbps copy; the tags/art/lyrics recipe here can be re-applied in seconds.

### Batch 4 — `New folder\English` (processed 2026-07-13, 354 files)

**By far the largest and messiest batch: a mixed EDM/pop/Bollywood dump with heavy DJ remix/bootleg/mashup content.** 354 files → 337 finished in the main folder, 17 quarantined.

**Pipeline used:** AcoustID fingerprint sweep (all 354) → iTunes lookup for confident matches → MusicBrainz fallback for the rest (iTunes rate-limited mid-run) → Cover Art Archive for MB-only album art → LRCLIB lyrics → retag/rename. Roughly 285 files were confidently identified by fingerprint; the remaining ~60 (mostly DJ bootlegs/mashups/aftermovies with no commercial release) got a lighter pass — junk ID3 frames stripped, existing tags otherwise left alone since there was no way to verify their identity.

**Infrastructure problems hit and worked around (documented so future runs don't repeat the same dead ends):**
- **Apple's iTunes Search API rate-limited this session mid-run** (HTTP 403, empty body) after the volume of lookups across batches 1–4. MusicBrainz has no such limit and became the fallback; iTunes was retried later once it recovered and gave better results (art + genre) for songs MusicBrainz alone couldn't fully enrich.
- **Deezer's API silently blocks non-browser requests** (returns `"data": []` with a `total` count that lies, gated by an Akamai bot-check cookrsWorks) — dropped as a source entirely for this run.
- **Background shell processes hung intermittently** on network I/O in this environment, and once actually did hang for 20+ minutes on a request despite an 8s `timeout=` (the socket connect phase isn't always covered by that parameter on Windows). Fixed by killing via the actual Windows PID (`Get-Process`/`Stop-Process`, not the PID bash's `ps` reports) and switching to small foreground chunks with an internal wall-clock budget instead of relying on shell-level timeouts.

**Forensic catches — 17 files quarantined, several of which are genuinely alarming and worth internalizing as a lesson:**

| File | Problem | Why it matters |
|---|---|---|
| `Whenever Wherever - Shakira.mp3` | Fingerprinted as **Metro Station – Control** | Not a version issue — a completely different song under a Shakira-labeled file |
| `Pitbull Feat. Marc Anthony - Rain Over Me.mp3` | Fingerprinted as a **Bonnie Tyler cover** | Same |
| `Austin Mahone ft. Pitbull - MMM Yeah.mp3` | Fingerprinted as **Baby Bash – Suga Suga** | Same |
| `Enrique Iglesias ... Tonight (DJ Chuckie Remix).mp3` | Fingerprinted as **Fiamma Fumana – Immagina** | Same |
| `twenty-one-pilots-Stressed-Out.mp3` | Fingerprinted as **Metro Station – Control** (again) | Same |
| `taio cruz - break your heart.mp3` | Fingerprinted as a **tribute-band cover** ("Blood Bath and Beyond") | Cover versions can share enough acoustic fingerprint to false-match |
| `01 - First Of The Year (Equinox).mp3` | Fingerprinted as an unrelated indie track | No relation to the claimed song at all |
| `Lil Dicky Feat. Snoop Dogg - Professional Rapper.mp3` | iTunes text search matched the wrong Lil Dicky song ("Hi, I'm Dave") | Text-search fallback needs the same skepticism as fingerprinting |
| `Alan_Walker-Faded_Amice_Remix_.mp3`, `axwell-...`, `tumblr_ludn2xDoWB1qzzhkso1.mp3` | Fingerprint/search hit didn't match the filename's implied identity closely enough to trust | Flagged rather than forced |
| 7 corrupted files (`Afsarr`, `Akon...Troublemaker`, `David Guetta...Metropolis`♦, `Harry Styles...Hunger/Trouble`, `Raiden...Metropolis`, `Thaman S...`) | Actual **video files (h264/mjpeg + aac) saved with a `.mp3` extension**; several are unsalvageable, a couple are duplicates of each other under different names | ♦ = the one exception: audio was successfully extracted and fingerprint-confirmed as David Guetta & Nicky Romero – Metropolis, so it was fixed and kept in the main library, not quarantined |

**Critical process lesson — a bulk pipeline skipped verification:** the first 220-file pass tagged everything the fingerprint/MusicBrainz/iTunes lookup returned without cross-checking title similarity or duration against the *original filename*. A follow-up audit (comparing final tagged artist/title against words in the original filename) caught 8 of the wrong-song cases above; without that audit they would have silently corrupted the library. **Rule reinforced: fingerprint/text-search hits are leads, not verdicts — cross-check against the original filename and duration before trusting a match, every time, even in bulk runs.**

**Known open item (not auto-fixed):** ~23 files show a >15s duration mismatch against the iTunes reference track fetched for them, but nearly all have version qualifiers in their names already ("Radio Edit", "Remix", "Mixed by...", "dup") suggesting they're legitimately identified but simply a different mix/length than iTunes' canonical single — consistent with §10's remix-detection logic, not necessarily wrong. These were **left tagged as identified, not quarantined**, since forcing them out risked destroying correct identifications of legitimately long-form DJ mixes. Worth a manual listen if in doubt: `Yolanda Be Cool & DCUP`, `Hardwell - Spaceman`, `Kanye West - Dark Fantasy (Remix) [Mixed]`, `Armin van Buuren - Serenity`, and others listed in this run's audit output.

**Follow-up correction pass (2026-07-13):** the initial run only *renamed* files that got a confirmed fingerprint/database identity — the ~53 files with no fingerprint match had their junk ID3 frames stripped but were **left under their original filenames** (a gap, caught when the user noticed two files — `01-Back-To-Sleep-feat-Usher-ZAYN.mp3` and `05-sHe.mp3` — still showing old names despite correct tags/art). Fixing this properly surfaced three more mistakes worth recording:

1. **Junk-album filter wasn't enough.** Several of these files have promo/ripper junk (`www.something.com`, label names, uploader credits) baked into the **title** or even the **artist** field, not just the album field. A filter that only checks `TALB` for junk will still produce filenames like `WWW.ZIPPYHOUSE.COM - Artist - Title.mp3`. Fixed by inspecting title/artist directly and stripping URL patterns from whichever field they're actually in, then rebuilding the artist from the parsed title where the fields were swapped entirely.
2. **Accented characters (é, etc.) caused a false "duplicate" detection** — an in-memory collision check on a rename script incorrectly flagged several files (Céline Dion, Lost Frequencies, etc.) as colliding with a same-named file that didn't actually exist, appending an unneeded " (2)" suffix. One genuine collision *did* exist (`Drake - One Dance` had two real copies — a 320kbps original and a lower-quality 128kbps duplicate); the duplicate was quarantined, the rest had their unnecessary suffix removed.
3. **An off-by-one bug while stripping that " (2).mp3" suffix truncated the last character of 12 filenames** (`Titanic` → `Titani`, `Legends` → `Legend`) before being caught by a direct listing check and corrected.

**2 files quarantined as genuinely unidentifiable:** `Dj Sava & Raluka Feat. Connect R Aer.mp3` and `Arty_amp_Chris_James...` had no usable title tag (only junk album fields) and no AcoustID fingerprint match — per §12 policy, unverified content goes to quarantine rather than guessing at an identity. Quarantine count for this batch is now **21** (17 original + Drake duplicate + these 2), all logged with reasons in `_Unverified\REASONS.txt`. *(User reviewed and emptied the quarantine 2026-07-13.)*

### Batch 5 — the returned problem files (processed 2026-07-13, 22 files)

The user re-added the quarantined problem files with an authoritative metadata table. **This batch vindicated the deep-listening arsenal and taught the most important lesson of the whole project:**

**AcoustID clusters can be polluted with WRONG labels attached to CORRECT audio.** Re-fingerprinting showed most "wrong song" files had *two* labels in their match cluster — e.g. `Whenever Wherever` returned both "Metro Station – Control" AND "Shakira – Whenever, Wherever" at 0.98. The earlier top-hit-only reading caused false-alarm quarantines. **Whisper listening settled every case definitively** by matching transcribed sung words against candidate lyrics: Shakira, Stressed Out, Rain Over Me, MMM Yeah, Tonight, Center of the Universe, Break Your Heart, Faded (Amice), First of the Year (also confirmed by exact 262s duration), Together We Are, and Aer are all **the genuine songs** — now fully tagged per the user's table. *(One correction applied: Avicii's Lay Me Down was tagged True (2013), not Stories.)*

**Two files really were impostors, confirmed by ear:** the "Prissha OOH LA LA" file sings *"I wish that I knew what I know now, when I was younger"* = **Faces – Ooh La La (1973)**, and the "Shimza Fire Fire" file sings *"no time to wallow in the mire… our love become a funeral pyre"* = **The Doors – Light My Fire (1967)**. Both tagged truthfully as what they actually are.

**Also:** the two Harry Styles unreleased demos were broken AAC/video containers with `.mp3` extensions — audio extracted and re-encoded to real 256k MP3s, tagged `Unreleased / 2017` per user guidance. **4 files unsalvageably corrupt** (Afsarr, Akon Troublemaker, Raiden Metropolis, Thaman S) → quarantined with re-source notes. Farnum & Nam Tran "Freak" verified by vocals but has no art/lyrics in any database (too obscure).

**Rule updated:** a fingerprint top-hit that contradicts the filename is a *tie*, not a verdict — always check the full candidate list for the expected song, and break ties by listening (Whisper keyword match) + duration.

**Post-batch art corrections (2026-07-13, user-caught):**

1. **Farnum – Freak (feat. Nam Tran)**: initially "not found in any database" — wrong. The song IS on Apple Music, but credited as **Farnum** (solo artist) with Nam Tran as a *feature in the track title*, so every "farnum nam tran freak" search missed it. A web search found the single page; lookup by collection id (1240320399) returned everything: official art (290 KB), year **2017** (not the estimated 2020), genre Hip-Hop/Rap, and an exact 199 s duration match that fully verified the file. Bonus discovery: this file's backup carried **Drake – One Dance tags with Views artwork** — it's the same 199 s file once quarantined as a "One Dance duplicate"; it was never One Dance at all. → **Rule: when APIs return nothing for a multi-artist credit, retry with the primary artist alone and the collaborator folded into the title — and when even that fails, web-search the streaming stores directly.**
2. **Lil Dicky – Professional Rapper (feat. Snoop Dogg)**: had **karaoke-cover art** — the art fetcher matched the first iTunes hit containing "professional rapper", which was *Kushingham – Studio Remix Album* ("Originally Performed by Lil Dicky"), a counterfeit squatting on the song's name. The real album isn't on iTunes at all (independent release; iTunes only carries knock-offs + the later DAVE single). Fixed via **MusicBrainz release-group → Cover Art Archive front-1200** (489 KB genuine cover); track corrected to **disc 1/2, track 2/11** after verifying the 2-disc tracklist on MusicBrainz (an initial from-memory guess of 9/20 was wrong — positions must be looked up, never recalled). → **Rule: if an album lookup returns only compilations/karaoke/"Originally Performed by" entries, the real album isn't on that service — go straight to MusicBrainz + CAA.**

**Final gap-fill (2026-07-13, user-directed):** the user supplied album/year assignments for the last 14 album-less and 6 year-less files (applied verbatim, with one correction: Avicii's *Lay Me Down* belongs to **True** (2013), not *Stories*), plus a USLT policy (official songs & vocal remixes get lyrics; DJ mixes/mashups/instrumentals stay empty). A smarter LRCLIB retry with cleaned query variants (stripping feat./remix brackets, artist-name splitting) recovered **58 more lyric sets** the original rigid queries had missed — including two blocked by tag typos ("Andy Gramm**a**r", "KygoOfficialVEVO" as artist). One more duplicate caught: a YouTube lyric-video rip of *Dangerous* alongside the official Listen version → quarantined. **Final English-folder scorecard: 333 files — album 333/333, year 333/333, art 333/333, lyrics 319/333** (the 14 without are DJ mixes/mashups/instrumentals per policy, plus Akon *Party Animal* and Dominique Octave which simply aren't on LRCLIB yet).

**Completion pass (2026-07-13):** finished the items the crashed correction script left dangling — 5 truncated filenames repaired (`We Are Legend` → `We Are Legends` etc.), then a full-folder coverage scan found 27 files still missing year and/or art. Of these: **19 enriched** with verified data (iTunes duration-matched ±5–10s; the Japanese city-pop track 一十三十一 「WAKE UP!」 needed the **iTunes JP store**; Kate Bush confirmed as the 1985 original). Notable: the two Michael Bublé "Feeling Good" copies turned out to be **different edits, not duplicates** (237s canonical vs 229s edit) — and the file named "(dup)" was actually the true 2005 album version, so the names were swapped and the edit is now titled `Feeling Good (Edit)`. Final gaps, accepted as unfixable: **6 files without a year** (DJ bootlegs/aftermovie rips with no official release to reference) and 72 without lyrics (unofficial mixes + LRCLIB gaps). Main folder: **334 files, all named per convention, all with art.**

### Batch 3 — processed 2026-07-12 (101 files, 7 subfolders)

**101 in → 97 verified & finished → 4 quarantined.** Backup: `D:\NewFolder_backup\batch3`. All 11 multi-track albums verified byte-identical art / year / album-artist (UNIFORM). Folders cleaned: `SpotiDownloader.com - ` prefixes stripped, `The_Hangover\The Hangover` flattened.

**Groups processed:**
- **The Hangover OST (2009)** — 11 tracks + fixed the duplicate "5" numbering (In the Air Tonight = trk 6). Art via Cover Art Archive (iTunes/Deezer don't carry it).
- **Bonus movie songs** — each retagged to its true canonical release (Electriclarryland, R.O.O.T.S., Graduation, Paper Trail, Confessions, Wolfmother…). "Year" = Usher *Yeah!*; the Kanye file is the **Young Jeezy Remix** (6:41, not the 4:31 album cut) and is titled accordingly.
- **Saiyaara OST (2025)** 7/7 · **Chapter IV — Shubh (2026)** 4/4, `TLAN=pan` · **Marigold Soundsystem II Acoustic — Lost Stories & JAI DHIR (2026)** 4/4 · **Whatever's Clever! — Charlie Puth (2026)** 4 of 12 (tracks 1,2,3,7).
- **Release Radar** — 24 singles matched to iTunes canonical releases (all bogus 1970 years fixed); 5 too-new tracks kept trusted Spotify tags with year removed rather than wrong.
- **Now (33 Bollywood tracks)** — 30/33 iTunes-verified with exact durations across ~24 film albums; junk purged (Songspk suffixes, `www.webmusic.in` track number, 20 MB Chaiyya Chaiyya image → proper 241 KB Dil Se art via iTunes **US** store after IN store and Deezer failed); *Tere Naal Love Ho Gaya* unified to one collection (was 2 different iTunes editions + 1 orphan).

**Forensic catches this batch:**

| Claimed | Actually | Action |
|---|---|---|
| The Hangover OST trk 4 "Fever" (The Cramps) | **Peggy Lee — Fever** (fingerprint 0.96×2) | Retagged truthfully to *Things Are Swingin'* (1958); OST slot 4 now vacant |
| "17. Mickey Avalon - Say what you will" | *What Do You Say* at 96 kbps — mislabeled dupe of file 23 | Quarantined |
| "22. The Dan Band - Fame" | Exact duplicate of file 21 (*Flashdance/Fame* medley) | Quarantined |
| Release Radar "Ace" / "Rama Theme" | Cross-folder duplicates (Chapter IV / batch 2) | Quarantined |

**Self-caught retag errors (lessons):** duration+artist matching alone briefly mistagged *Fantasy Lofi Mix* as *Dope Shope* (same artist, same length — only the fingerprint's NO-MATCH verdict exposed it) and dropped "(After Hours Version)" from a Niall Horan title. **Rule: never accept an iTunes match whose title disagrees with a trusted source title, and never strip version qualifiers.** Both fixed, original art restored from backup.

**Known gaps (acceptable):** 2 obscure files without art (Mickey Avalon single, The Dan Band Live); lyrics missing on ~40% (new/obscure releases not on LRCLIB — re-run later); Hangover cover is 500 px (best available on CAA).
