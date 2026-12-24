"""Pobierz wyłącznie wagi ONNX i tokenizer dla obrazu Knowledge."""

import hashlib
import shutil
import urllib.request
from pathlib import Path

REVISION = "761b726dd34fb83930e26aab4e9ac3899aa1fa78"
BASE = f"https://huggingface.co/Xenova/multilingual-e5-small/resolve/{REVISION}"
FILES = {
    "tokenizer.json": "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
    "onnx/model_quantized.onnx": "f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193",
}

for name, checksum in FILES.items():
    path = Path("/app/model") / Path(name).name
    path.parent.mkdir(exist_ok=True)
    with urllib.request.urlopen(f"{BASE}/{name}", timeout=120) as response, path.open("wb") as file:
        shutil.copyfileobj(response, file)
    with path.open("rb") as file:
        if hashlib.file_digest(file, "sha256").hexdigest() != checksum:
            raise RuntimeError(f"Błędna suma kontrolna {name}")
