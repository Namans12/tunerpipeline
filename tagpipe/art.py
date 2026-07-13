"""Stage 5 (§5): one canonical HQ image per album.

Master 3000x3000 saved to _pipeline/art/, embed version resized to <=1200px q90.
Sources: plan.csv art_url (iTunes) > iTunes album search > MusicBrainz+CAA.
"""
import io
import os

from . import util
from .plan import read_plan

try:
    from PIL import Image
    HAVE_PIL = True
except ImportError:
    HAVE_PIL = False

EMBED_MAX = 1200
EMBED_QUALITY = 90


def art_dir(folder: str) -> str:
    d = os.path.join(util.pipe_dir(folder), "art")
    os.makedirs(d, exist_ok=True)
    return d


def master_path(folder: str, album: str) -> str:
    return os.path.join(art_dir(folder), f"cover - {util.sanitize(album)}.jpg")


def embed_path(folder: str, album: str) -> str:
    return os.path.join(art_dir(folder), f"embed - {util.sanitize(album)}.jpg")


def fetch_url(url: str) -> bytes | None:
    if url.startswith("caa:"):
        return util.caa_front(url[4:])
    try:
        r = util.HTTP.get(url, min_gap=0.5, timeout=60)
        if r.ok and len(r.content) > 5000:
            return r.content
    except Exception:
        pass
    return None


def search_album_art(artist: str, album: str) -> bytes | None:
    # iTunes album search, counterfeit-filtered (§5 pitfall 1)
    results = util.itunes_multi_country(
        "search", {"term": f"{artist} {album}", "entity": "album", "limit": 5})
    for r in results or []:
        name = r.get("collectionName", "")
        if util.is_counterfeit(name):
            continue
        if util.token_overlap(album, name) < 0.5:
            continue
        data = fetch_url((r.get("artworkUrl100") or "").replace("100x100", "3000x3000"))
        if data:
            return data
    # MusicBrainz release-group -> CAA (§5.3)
    data = util.musicbrainz("release-group", {
        "query": f'releasegroup:"{album}" AND artist:"{artist}"', "limit": 3})
    for rg in (data or {}).get("release-groups", []):
        if util.token_overlap(album, rg.get("title", "")) < 0.5:
            continue
        img = util.caa_front(rg["id"])
        if img:
            return img
    return None


def make_embed(master: bytes) -> bytes:
    if not HAVE_PIL:
        return master  # graceful degradation; check stage flags oversized art
    img = Image.open(io.BytesIO(master)).convert("RGB")
    if max(img.size) > EMBED_MAX:
        img.thumbnail((EMBED_MAX, EMBED_MAX), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=EMBED_QUALITY)
    return buf.getvalue()


def run(folder: str, **_) -> int:
    rows = read_plan(folder)
    albums: dict[str, dict] = {}
    for r in rows:
        alb = r.get("album", "").strip()
        if alb and alb not in albums:
            albums[alb] = r
    print(f"{len(albums)} unique album(s) in plan.csv")
    missing = 0
    for alb, r in albums.items():
        mp = master_path(folder, alb)
        if os.path.exists(mp):
            data = open(mp, "rb").read()
            print(f"  cached   {alb}")
        else:
            data = (fetch_url(r["art_url"]) if r.get("art_url") else None) \
                or search_album_art(r.get("albumartist") or r.get("artist", ""), alb)
            if not data:
                print(f"  !! NO ART {alb} — find manually, save as: {mp}")
                missing += 1
                continue
            with open(mp, "wb") as fh:
                fh.write(data)
            print(f"  fetched  {alb} ({len(data)//1024} KB master)")
        emb = make_embed(data)
        with open(embed_path(folder, alb), "wb") as fh:
            fh.write(emb)
    if missing:
        print(f"\n{missing} album(s) without art. Drop a JPEG at the paths above "
              "and re-run this stage (it will build the embed version).")
    if not HAVE_PIL:
        print("Pillow not installed — embedding masters as-is (may be oversized). "
              "pip install Pillow for proper 1200px embeds.")
    return 0
