"""Downloads the files that the simulations need and that are not ours to redistribute.

Run: python3 sim/downloads.py      They are saved in sim/downloads.
Every file must match its checksum, so a changed file cannot alter the results unnoticed.
"""
import hashlib
import io
import os
import sys
import time
import urllib.error
import urllib.request
import zipfile

FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "downloads")
GITHUB = "https://raw.githubusercontent.com/"
FILES = {  # name: (address, file inside a zip archive, SHA-256)
    "fds4465.mod": ("https://www.onsemi.com/download/models/mod/fds4465.mod", None, "d2c7e8f17a86cc4b73e02c13703d1d935f0f2a1bd841a495193469cae0774f64"),
    "tlv7021.lib": ("https://www.ti.com/lit/zip/slvmdn4", "tlv7021.lib", "52c06cce9bbabb11b47ac2cdc204fb15bc030dc7739160c384272d3469e7afae"),
    # Diodes' own library of MOSFETs, from a copy: diodes.com refuses automatic downloads
    "diodes-p-20v.txt": (GITHUB + "peteut/spice-models/f9a7f37b9f58dd87021d0f41eff56a455cb4a23b/"
                         "diodes/mosfet/mosfets_p-channel_p-channel-20v.txt", None, "f43692f7894340e6b061c123998d960df7a1dc0f3323c403d65c9553d9d45165"),
    "bootrom.ts": (GITHUB + "wokwi/rp2040js/v1.4.4/demo/bootrom.ts", None, "99f8a1f813ce3aa9415884de3fb6c5b962d3c6fa0394b05413ad3c7b3c39ec62"),
    "micropython.uf2": ("https://micropython.org/resources/firmware/RPI_PICO-20250911-v1.26.1.uf2", None, "fc2a8096e0d999d3caca11b34381854599d68aee3e905d3cccbd5247ca78d07c"),
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def fetch(name):
    address, member, expected = FILES[name]
    path = os.path.join(FOLDER, name)
    if os.path.exists(path):
        with open(path, "rb") as file:
            if digest(file.read()) == expected:
                return "already there"
    request = urllib.request.Request(address, headers={"User-Agent": "Mozilla/5.0"})
    for wait in (5, 15, 30, None):             # GitHub sometimes turns shared machines away for a moment
        try:
            with urllib.request.urlopen(request, timeout=60) as answer:
                data = answer.read()
            break
        except urllib.error.URLError as problem:
            if wait is None or getattr(problem, "code", 429) not in (429, 500, 502, 503, 504):
                sys.exit(f"{name}: {address}: {problem}")
            print(f"{name}: {problem}, trying again in {wait} s", flush=True)
            time.sleep(wait)
    if member:
        data = zipfile.ZipFile(io.BytesIO(data)).read(member)
    if digest(data) != expected:
        sys.exit(f"{name}: unexpected content, SHA-256 {digest(data)}")
    with open(path, "wb") as file:
        file.write(data)
    return "downloaded"


if __name__ == "__main__":
    os.makedirs(FOLDER, exist_ok=True)
    for name in FILES:
        print(f"{name}: {fetch(name)}")
