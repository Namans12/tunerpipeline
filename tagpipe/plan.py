"""Stage 4 (§3): build the reviewable plan.csv — the single source of truth.

For every main-folder file, combine:
  - the fingerprint identity from verify.csv (when OK/TIE),
  - existing tags (cleaned of URL junk),
  - canonical release data from iTunes (fallback MusicBrainz),
and write one row per file. THE USER REVIEWS/EDITS plan.csv BEFORE `retag`.
"""
import csv
import os

from mutagen.mp3 import MP3
from mutagen.id3 import ID3, ID3NoHeaderError

from . import util

PLAN_COLS = ["filename", "title", "artist", "albumartist", "album",
             "track", "track_total", "disc", "disc_total", "year", "genre",
             "lang", "art_url", "status", "note"]


def read_verify(folder: str) -> dict:
    path = os.path.join(folder, util.PIPE_DIR, "verify.csv")
    if not os.path.exists(path):
        return {}
    with open(path, newline="", encoding="utf-8") as fh:
        return {r["filename"]: r for r in csv.DictReader(fh)}


def existing_tags(path: str) -> dict:
    try:
        tags = ID3(path)
    except (ID3NoHeaderError, Exception):
        return {}
    text = lambda k: util.strip_url_junk(util.straighten(
        str(tags.get(k, "")))) if tags.get(k) else ""
    return {"title": text("TIT2"), "artist": text("TPE1"),
            "albumartist": text("TPE2"), "album": text("TALB"),
            "track": text("TRCK"), "year": (text("TDRC") or text("TYER"))[:4],
            "genre": text("TCON")}


def enrich_itunes(artist: str, title: str, duration: float) -> dict | None:
    """Find the canonical release; duration-check ±10 s; retry primary artist alone
    when combined credits hide the release (§5 pitfall 2)."""
    queries = [f"{artist} {title}"]
    if any(sep in artist for sep in ("&", ",", " x ", " X ")):
        primary = artist.replace(" x ", "&").replace(" X ", "&")
        primary = primary.split("&")[0].split(",")[0].strip()
        queries.append(f"{primary} {title}")
    for q in queries:
        results = util.itunes_multi_country(
            "search", {"term": q, "entity": "song", "limit": 10})
        for r in results or []:
            if util.is_counterfeit(r.get("collectionName", "")):
                continue
            if util.token_overlap(title, r.get("trackName", "")) < 0.5:
                continue
            dur = (r.get("trackTimeMillis") or 0) / 1000
            dur_ok = abs(dur - duration) <= 10 if dur else False
            return {"title": r["trackName"], "artist": r["artistName"],
                    "album": r.get("collectionName", ""),
                    "track": r.get("trackNumber"), "track_total": r.get("trackCount"),
                    "disc": r.get("discNumber", 1), "disc_total": r.get("discCount", 1),
                    "year": (r.get("releaseDate") or "")[:4],
                    "genre": r.get("primaryGenreName", ""),
                    "art_url": (r.get("artworkUrl100") or "").replace(
                        "100x100", "3000x3000"),
                    "duration_ok": dur_ok}
        if util.HTTP.itunes_blocked:
            break
    return None


def enrich_musicbrainz(artist: str, title: str, duration: float) -> dict | None:
    data = util.musicbrainz("recording", {
        "query": f'recording:"{title}" AND artist:"{artist}"', "limit": 5})
    for rec in (data or {}).get("recordings", []):
        if util.token_overlap(title, rec.get("title", "")) < 0.5:
            continue
        length = (rec.get("length") or 0) / 1000
        releases = rec.get("releases") or []
        rel = next((r for r in releases
                    if (r.get("release-group") or {}).get("primary-type") == "Album"
                    and not (r.get("release-group") or {}).get("secondary-types")),
                   releases[0] if releases else None)
        if not rel:
            continue
        media = (rel.get("media") or [{}])[0]
        track = (media.get("track") or [{}])[0] if media.get("track") else {}
        rg = rel.get("release-group") or {}
        return {"title": rec["title"],
                "artist": "; ".join(a["artist"]["name"]
                                    for a in rec.get("artist-credit", [])
                                    if isinstance(a, dict) and a.get("artist"))
                          or artist,
                "album": rel.get("title", ""),
                "track": track.get("number"), "track_total": media.get("track-count"),
                "disc": 1, "disc_total": rel.get("media") and len(rel["media"]) or 1,
                "year": (rel.get("date") or "")[:4], "genre": "",
                "art_url": f"caa:{rg['id']}" if rg.get("id") else "",
                "duration_ok": abs(length - duration) <= 10 if length else False}
    return None


def run(folder: str, offline: bool = False, **_) -> int:
    verify = read_verify(folder)
    rows = []
    for f in util.list_mp3s(folder):
        rel = os.path.relpath(f, folder)  # unique identity across subfolders
        base = os.path.basename(f)  # for filename-split fallback / display only
        try:
            duration = MP3(f).info.length
        except Exception as e:
            print(f"  SKIP unreadable {rel}: {e}")
            continue
        tags = existing_tags(f)
        v = verify.get(rel, {})
        verdict = v.get("verdict", "")

        # identity: fingerprint (OK/TIE) > cleaned existing tags > filename split
        if verdict in ("OK", "TIE") and " - " in v.get("match", ""):
            artist, title = v["match"].split(" - ", 1)
            status = "verified" if verdict == "OK" else "tie-check-me"
        elif tags.get("artist") and tags.get("title"):
            artist, title = tags["artist"], tags["title"]
            status = "unverified-tags"
        else:
            parts = util.straighten(os.path.splitext(base)[0]).split(" - ")
            artist = parts[0].strip() if len(parts) > 1 else ""
            title = (parts[1] if len(parts) > 1 else parts[0]).strip()
            status = "unverified-filename"

        row = {"filename": rel, "title": title, "artist": artist,
               "albumartist": artist, "album": tags.get("album", ""),
               "track": "", "track_total": "", "disc": 1, "disc_total": 1,
               "year": tags.get("year", ""), "genre": tags.get("genre", ""),
               "lang": "", "art_url": "", "status": status, "note": v.get("note", "")}
        trk = tags.get("track", "")
        if "/" in trk:
            row["track"], row["track_total"] = trk.split("/", 1)
        elif trk:
            row["track"] = trk

        if not offline and artist and title:
            enr = enrich_itunes(artist, title, duration) or \
                  enrich_musicbrainz(artist, title, duration)
            if enr:
                dur_ok = enr.pop("duration_ok")
                # §5 pitfall 5: never accept a match whose title disagrees
                if util.token_overlap(title, enr["title"]) >= 0.5:
                    # never strip version qualifiers: keep the longer title
                    if util.VERSION_HINT_RE.search(title) and \
                       not util.VERSION_HINT_RE.search(enr["title"]):
                        enr["title"] = title
                    row.update({k: v for k, v in enr.items() if v not in ("", None)})
                    if not dur_ok:
                        row["note"] = (row["note"] + " | " if row["note"] else "") + \
                            "duration mismatch vs canonical — edit/remix? (§10)"
                    elif row["status"].startswith("unverified"):
                        row["status"] = "enriched"
        if util.NO_LYRICS_RE.search(title):
            row["lang"] = row["lang"] or ""
            row["note"] = (row["note"] + " | " if row["note"] else "") + \
                "no-lyrics policy candidate (mix/instrumental)"
        rows.append(row)
        print(f"  {row['status']:20} {rel}")

    out = os.path.join(util.pipe_dir(folder), "plan.csv")
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=PLAN_COLS)
        w.writeheader()
        w.writerows(rows)
    print(f"\nPlan written: {out}  ({len(rows)} rows)")
    print("REVIEW AND EDIT plan.csv NOW — fix albums/tracks/years, set lang, "
          "resolve 'tie-check-me' rows — then run: art -> lyrics -> retag")
    return 0


def read_plan(folder: str) -> list[dict]:
    path = os.path.join(folder, util.PIPE_DIR, "plan.csv")
    if not os.path.exists(path):
        raise SystemExit("No plan.csv — run the `plan` stage first.")
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))
