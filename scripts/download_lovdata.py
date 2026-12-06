"""Download Lovdata's public data archives into data/raw/ (skips files already there)."""

import os
import sys
import urllib.request

BASE = "https://api.lovdata.no/v1/publicData/get/"
FILES = ["gjeldende-lover.tar.bz2", "gjeldende-sentrale-forskrifter.tar.bz2"]
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw")


def download(name: str, folder: str = RAW) -> str:
    os.makedirs(folder, exist_ok=True)
    target = os.path.join(folder, name)
    if os.path.exists(target):
        print(f"skip {name} (already downloaded)")
        return target
    print(f"downloading {name} ...")
    tmp = target + ".part"
    req = urllib.request.Request(BASE + name, headers={"User-Agent": "rag-project-ingest"})
    with urllib.request.urlopen(req, timeout=120) as resp, open(tmp, "wb") as out:
        while chunk := resp.read(1 << 20):
            out.write(chunk)
    os.replace(tmp, target)
    print(f"saved {target}")
    return target


def main() -> int:
    for name in FILES:
        download(name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
