"""Stage 7 (§4, §7, §8): write tags (ID3v2.3/UTF-16), embed art, keep/insert lyrics,
rename to `$Artist - $Song_name - $Album.mp3`.

Safety: dry-run by default; --apply requires an existing backup (or --force).
Collision handling per §7: NFC+casefold keys; genuine collision keeps higher bitrate.
"""
import os

from mutagen.mp3 import MP3
from mutagen.id3 import (ID3, ID3NoHeaderError, TIT2, TPE1, TPE2, TALB, TRCK,
                         TPOS, TDRC, TCON, TLAN, APIC, USLT)

from . import util, backup as backup_mod
from .plan import read_plan
from .art import embed_path
from .lyrics import lyric_path


def target_name(row: dict) -> str:
    artist = util.straighten(row["artist"]).strip()
    title = util.straighten(row["title"]).strip()
    album = util.straighten(row["album"]).strip()
    if len(artist) > 90:
        artist = artist[:87] + "..."
    if len(title) > 90:
        title = title[:87] + "..."
    if len(album) > 60:
        album = album[:57] + "..."
    parts = [p for p in (artist, title, album) if p]
    name = util.sanitize(" - ".join(parts))
    if len(name) > 220:
        name = name[:217] + "..."
    return name + ".mp3"


def run(folder: str, apply: bool = False, force: bool = False, **_) -> int:
    rows = read_plan(folder)
    if apply and not force and not backup_mod.backup_exists(folder):
        print("No backup recorded — run the `backup` stage first (or use --force).")
        return 1

    # -------- collision pre-pass (§7)
    by_key: dict[str, list[dict]] = {}
    for r in rows:
        by_key.setdefault(util.norm_key(target_name(r)), []).append(r)
    losers = set()
    for key, group in by_key.items():
        if len(group) < 2:
            continue
        def bitrate(row):
            try:
                return MP3(os.path.join(folder, row["filename"])).info.bitrate
            except Exception:
                return 0
        group.sort(key=bitrate, reverse=True)
        for dup in group[1:]:
            losers.add(dup["filename"])
            print(f"  COLLISION: {dup['filename']} -> same target as "
                  f"{group[0]['filename']}; lower bitrate copy will be quarantined")

    mode = "APPLY" if apply else "DRY-RUN"
    print(f"\n[{mode}] {len(rows)} file(s)")
    done = 0
    art_cache: dict[str, bytes] = {}
    for r in rows:
        fname = r["filename"]
        path = os.path.join(folder, fname)
        if not os.path.exists(path):
            print(f"  MISSING   {fname}")
            continue
        if fname in losers:
            if apply:
                util.quarantine(folder, path, "duplicate (lower bitrate copy)")
            else:
                print(f"  would-quarantine dup: {fname}")
            continue
        new_name = target_name(r)
        if not apply:
            print(f"  {fname}\n    -> {new_name}"
                  f"  [{r['album'] or 'NO ALBUM'} | trk {r['track'] or '?'} | "
                  f"{r['year'] or 'NO YEAR'}]")
            continue

        try:
            tags = ID3(path)
        except ID3NoHeaderError:
            tags = ID3()
        old_lyrics = [f.text for f in tags.getall("USLT") if str(f.text).strip()]
        for junk in util.JUNK_FRAMES:
            tags.delall(junk)
        tags.delall("APIC")
        tags.delall("USLT")

        enc = 1  # UTF-16, §4
        tags.add(TIT2(encoding=enc, text=util.straighten(r["title"])))
        tags.add(TPE1(encoding=enc, text=r["artist"]))
        tags.add(TPE2(encoding=enc, text=r["albumartist"] or r["artist"]))
        if r["album"]:
            tags.add(TALB(encoding=enc, text=r["album"]))
        if r["track"]:
            trk = r["track"] + (f"/{r['track_total']}" if r["track_total"] else "")
            tags.add(TRCK(encoding=enc, text=trk))
        tags.add(TPOS(encoding=enc,
                      text=f"{r['disc'] or 1}/{r['disc_total'] or 1}"))
        if r["year"]:
            tags.add(TDRC(encoding=enc, text=r["year"]))
        if r["genre"]:
            tags.add(TCON(encoding=enc, text=r["genre"]))
        if r["lang"]:
            tags.add(TLAN(encoding=enc, text=r["lang"]))

        if r["album"]:
            ep = embed_path(folder, r["album"])
            if r["album"] not in art_cache and os.path.exists(ep):
                art_cache[r["album"]] = open(ep, "rb").read()
            if r["album"] in art_cache:
                tags.add(APIC(encoding=0, mime="image/jpeg", type=3,
                              desc="Cover", data=art_cache[r["album"]]))

        lp = lyric_path(folder, fname)
        lang = r["lang"] or "eng"
        if os.path.exists(lp) and not util.NO_LYRICS_RE.search(r["title"]):
            text = open(lp, encoding="utf-8").read()
            tags.add(USLT(encoding=enc, lang=lang, desc="", text=text))
        elif old_lyrics and not util.NO_LYRICS_RE.search(r["title"]):
            tags.add(USLT(encoding=enc, lang=lang, desc="", text=old_lyrics[0]))

        tags.save(path, v2_version=3)
        new_path = os.path.join(folder, new_name)
        if util.norm_key(os.path.basename(path)) != util.norm_key(new_name):
            os.rename(path, new_path)
        elif os.path.basename(path) != new_name:  # case-only change
            os.rename(path, new_path)
        done += 1
        print(f"  DONE  {new_name}")

    if apply:
        print(f"\nRetagged & renamed {done} file(s). Now run the `check` stage.")
    else:
        print("\nDry-run only. Re-run with --apply to write tags and rename.")
    return 0
