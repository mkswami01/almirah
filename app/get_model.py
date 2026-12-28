"""Fetches the included local model (3.3 GB) from Hugging Face, once: python get_model.py
This exact version was tested with Almirah, and each file is checked against its checksum before it is used."""
import hashlib
import sys
import urllib.error
import urllib.request

from local_model import HOME

FROM = "https://huggingface.co/unsloth/Qwen3.5-4B-GGUF/resolve/e87f176479d0855a907a41277aca2f8ee7a09523/"
FILES = (("Qwen3.5-4B-Q4_K_M.gguf", "qwen3.5-4b.gguf", 2740937888, "00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4"),
         ("mmproj-F16.gguf", "pictures/mmproj-F16.gguf", 672423616, "cd88edcf8d031894960bb0c9c5b9b7e1fea6ebee02b9f7ce925a00d12891f864"))


def get(url, to, size, checksum) -> None:
    if to.exists() and to.stat().st_size == size:
        return print(f"{to.name}: already here")
    to.parent.mkdir(parents=True, exist_ok=True)
    part = to.with_name(to.name + ".part")  # so half a file is never used, and a stopped download goes on
    have = part.stat().st_size if part.exists() else 0
    if have < size:
        request = urllib.request.Request(url, headers={"Range": f"bytes={have}-"} if have else {})
        with urllib.request.urlopen(request, timeout=60) as r:
            if r.status != 206:
                have = 0
            with part.open("ab" if have else "wb") as f:
                shown = -1
                while block := r.read(1 << 20):
                    f.write(block)
                    have += len(block)
                    if have * 20 // size != shown:
                        shown = have * 20 // size
                        print(f"{to.name}: {shown * 5}%", flush=True)
    with part.open("rb") as f:
        good = hashlib.file_digest(f, "sha256").hexdigest() == checksum
    if not good:
        if part.stat().st_size >= size:
            part.unlink()
        sys.exit(f"{to.name} didn't arrive complete. Run this again.")
    part.rename(to)
    print(f"{to.name}: ready")


if __name__ == "__main__":
    try:
        for name, to, size, checksum in FILES:
            get(FROM + name, HOME / to, size, checksum)
    except (urllib.error.URLError, OSError) as e:
        sys.exit(f"The download stopped ({type(e).__name__}). Run this again to go on from there.")
