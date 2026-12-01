"""Install fixed NLTK corpora from verified official archives."""
from hashlib import file_digest, sha256
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from urllib.request import HTTPRedirectHandler, build_opener


CORPUS_URL = "https://raw.githubusercontent.com/nltk/nltk_data/gh-pages/packages/corpora"
# Sizes and SHA-256 hashes from the official nltk_data index.xml.
CORPORA = {
    "framenet_v17": (99207152, "22f6aad6fb799ba4dbed0440714e1118442ad7d7345351de37428581284f471c"),
    "wordnet": (10775600, "cbda5ea6eef7f36a97a43d4a75f85e07fccbb4f23657d27b4ccbc93e2646ab59"),
    "omw-1.4": (26634772, "3b941e664852f3297b6040236626065796a2aaf7d7f9eec8779a3beaa1096c2d"),
}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("Unexpected redirect from the official corpus archive URL")


def verified_archive(directory, name, opener):
    expected_size, expected_hash = CORPORA[name]
    archive = directory / f"{name}.zip"
    if archive.is_file() and archive.stat().st_size == expected_size:
        with archive.open("rb") as source:
            if file_digest(source, "sha256").hexdigest() == expected_hash:
                return archive

    print(f"Downloading verified NLTK archive: {name}", flush=True)
    digest, size = sha256(), 0
    temporary = None
    try:
        with NamedTemporaryFile(dir=directory, prefix=f".{name}-", suffix=".part", delete=False) as target:
            temporary = Path(target.name)
            with opener.open(f"{CORPUS_URL}/{name}.zip", timeout=60) as response:
                while chunk := response.read(min(1024 * 1024, expected_size - size + 1)):
                    size += len(chunk)
                    if size > expected_size:
                        raise ValueError(f"Archive exceeds its published size: {name}")
                    digest.update(chunk)
                    target.write(chunk)
        if size != expected_size or digest.hexdigest() != expected_hash:
            raise ValueError(f"Archive size or SHA-256 mismatch: {name}")
        temporary.replace(archive)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return archive


def install_corpora(data_dir):
    import nltk
    from nltk.downloader import unzip

    data_dir = Path(data_dir).resolve()
    corpora = data_dir / "corpora"
    corpora.mkdir(parents=True, exist_ok=True)
    if str(data_dir) not in nltk.data.path:
        nltk.data.path.insert(0, str(data_dir))
    opener = build_opener(NoRedirect())
    archives = {name: verified_archive(corpora, name, opener) for name in CORPORA}

    # FrameNet is loaded as a directory. The two WordNet corpora can stay zipped.
    frame_dir = corpora / "framenet_v17"
    if not (frame_dir / "frameIndex.xml").is_file():
        if frame_dir.exists():
            raise FileExistsError(f"Move the incomplete FrameNet directory aside and retry: {frame_dir}")
        with TemporaryDirectory(dir=corpora, prefix=".cfqg-framenet-") as staging:
            unzip(str(archives["framenet_v17"]), staging, verbose=False)
            extracted = Path(staging) / frame_dir.name
            if not (extracted / "frameIndex.xml").is_file():
                raise ValueError("The verified FrameNet archive has no frame index")
            extracted.rename(frame_dir)
    for resource in ("framenet_v17", "wordnet.zip", "omw-1.4.zip"):
        nltk.data.find(f"corpora/{resource}", paths=[str(data_dir)])
    print(f"NLTK corpora ready in {corpora}", flush=True)
