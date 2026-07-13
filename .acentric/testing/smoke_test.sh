#!/usr/bin/env bash
# tagpipe smoke test: generates a messy fake library with ffmpeg, runs the
# offline stages end-to-end, and asserts the final state.
# Requires: python3 + requirements.txt installed + ffmpeg.
set -e
cd "$(dirname "$0")/../.."
WORK=$(mktemp -d)/demo
mkdir -p "$WORK"
echo "== generating fake library in $WORK"

for i in 1 2 3; do
  ffmpeg -y -loglevel quiet -f lavfi -i "sine=frequency=$((300 + i * 100)):duration=3" -b:a 128k "$WORK/track$i.mp3"
done
ffmpeg -y -loglevel quiet -f lavfi -i "sine=frequency=800:duration=3" -b:a 192k "$WORK/single.mp3"

python3 - "$WORK" <<'EOF'
import os, sys
from mutagen.id3 import ID3, TIT2, TPE1, TALB, TDRC, COMM, PRIV, USLT, APIC
w = sys.argv[1]
big = b"\xff\xd8\xff" + os.urandom(2_000_000)
def tag(f, title, artist, album, year, junk=False, art=None, lyr=None):
    t = ID3()
    t.add(TIT2(encoding=1, text=title)); t.add(TPE1(encoding=1, text=artist))
    t.add(TALB(encoding=1, text=album)); t.add(TDRC(encoding=1, text=year))
    if junk:
        t.add(COMM(encoding=1, lang="eng", desc="", text="ripped by www.junksite.com"))
        t.add(PRIV(owner="junk", data=b"x"))
    if art: t.add(APIC(encoding=0, mime="image/jpeg", type=3, desc="", data=art))
    if lyr: t.add(USLT(encoding=1, lang="eng", desc="", text=lyr))
    t.save(f, v2_version=3)
tag(f"{w}/track1.mp3", "Don\u2019t Stop", "Demo Band", "Great Album", "2014", junk=True, art=big, lyr="la la la")
tag(f"{w}/track2.mp3", "Good Song", "Demo Band", "Promo Only Hot Hits 2015", "2015")
tag(f"{w}/track3.mp3", "Third Song www.junksite.com", "Demo Band", "Great Album", "2019", art=b"\xff\xd8\xffsmall")
tag(f"{w}/single.mp3", "Lonely Single", "Other Artist", "", "", junk=True)
EOF

echo "== audit / backup / plan (offline)"
python3 -m tagpipe audit  --folder "$WORK"
python3 -m tagpipe backup --folder "$WORK"
python3 -m tagpipe plan   --folder "$WORK" --offline

echo "== simulate user review of plan.csv + manual art masters"
python3 - "$WORK" <<'EOF'
import csv, sys, os
w = sys.argv[1]
p = os.path.join(w, "_pipeline", "plan.csv")
rows = list(csv.DictReader(open(p, encoding="utf-8")))
fix = {
 "track1.mp3": dict(album="Great Album", track="1", track_total="3", year="2014", genre="Pop"),
 "track2.mp3": dict(album="Great Album", track="2", track_total="3", year="2014", genre="Pop"),
 "track3.mp3": dict(album="Great Album", track="3", track_total="3", year="2014", genre="Pop"),
 "single.mp3": dict(album="Lonely Single - Single", track="1", track_total="1", year="2021", genre="Pop"),
}
for r in rows:
    r.update(fix.get(r["filename"], {})); r["status"] = "reviewed"
with open(p, "w", newline="", encoding="utf-8") as fh:
    wr = csv.DictWriter(fh, fieldnames=rows[0].keys()); wr.writeheader(); wr.writerows(rows)
from PIL import Image
ad = os.path.join(w, "_pipeline", "art"); os.makedirs(ad, exist_ok=True)
Image.new("RGB", (2000, 2000), (40, 90, 160)).save(os.path.join(ad, "cover - Great Album.jpg"), quality=95)
Image.new("RGB", (800, 800), (160, 60, 40)).save(os.path.join(ad, "cover - Lonely Single - Single.jpg"), quality=95)
EOF

echo "== art / retag dry-run / retag apply / check"
python3 -m tagpipe art   --folder "$WORK"
python3 -m tagpipe retag --folder "$WORK"
python3 -m tagpipe retag --folder "$WORK" --apply
python3 -m tagpipe check --folder "$WORK"

echo "== asserting final filenames"
test -f "$WORK/Demo Band - Don't Stop - Great Album.mp3"
test -f "$WORK/Demo Band - Good Song - Great Album.mp3"
test -f "$WORK/Demo Band - Third Song - Great Album.mp3"
test -f "$WORK/Other Artist - Lonely Single - Lonely Single - Single.mp3"
echo "SMOKE TEST PASSED"
