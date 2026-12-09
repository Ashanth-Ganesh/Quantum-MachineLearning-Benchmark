from gzip import decompress
from hashlib import md5
from pathlib import Path
from urllib.request import urlopen

ROOT = Path("/opt/mnist/MNIST/raw")
BASE = "https://ossci-datasets.s3.amazonaws.com/mnist/"
FILES = {
    "train-images-idx3-ubyte.gz": "f68b3c2dcbeaaa9fbdd348bbdeb94873",
    "train-labels-idx1-ubyte.gz": "d53e105ee54ea40749a09fcbcd1e9432",
    "t10k-images-idx3-ubyte.gz": "9fb629c4189551a2d022fa330f9573f3",
    "t10k-labels-idx1-ubyte.gz": "ec29112dd5afa0611ce80d1b7f02629c",
}

ROOT.mkdir(parents=True, exist_ok=True)
for name, expected in FILES.items():
    with urlopen(BASE + name, timeout=60) as response:
        compressed = response.read()
    if md5(compressed).hexdigest() != expected:
        raise ValueError(f"MNIST integrity check failed: {name}")
    (ROOT / name[:-3]).write_bytes(decompress(compressed))
