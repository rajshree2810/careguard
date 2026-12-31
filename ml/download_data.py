"""Download NASA C-MAPSS into data/raw. Tries NASA first, then a public GitHub mirror."""
import io, sys, urllib.request, zipfile
from pathlib import Path
RAW = Path(__file__).resolve().parents[1] / "data" / "raw"; RAW.mkdir(parents=True, exist_ok=True)
NASA = "https://data.nasa.gov/docs/legacy/CMAPSSData.zip"
MIRROR = "https://raw.githubusercontent.com/ericlrf/rul/main/CMAPSSData/{}.txt"
names = [f"{k}_FD00{i}" for i in range(1, 5) for k in ("train", "test", "RUL")]
try:
    z = zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(NASA, timeout=60).read()))
    for n in names: (RAW / f"{n}.txt").write_bytes(z.read(f"{n}.txt"))
    print("downloaded from NASA")
except Exception as e:
    print("NASA download failed (", e, ") - using GitHub mirror")
    for n in names: (RAW / f"{n}.txt").write_bytes(urllib.request.urlopen(MIRROR.format(n), timeout=60).read())
print("ok:", len(names), "files in", RAW)
