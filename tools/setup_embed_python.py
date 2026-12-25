import hashlib
import shutil
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

PBS_TAG = "20261215"
PBS_PYTHON_VERSION = "3.12.16"
PBS_DARWIN_ASSETS = {
    "aarch64": (
        f"cpython-{PBS_PYTHON_VERSION}+{PBS_TAG}-aarch64-apple-darwin-install_only_stripped.tar.gz",
        "608715a9847420a9928bdf8d2fb8138b85fdd688880a5f957c25513160597255",
    ),
    "x86_64": (
        f"cpython-{PBS_PYTHON_VERSION}+{PBS_TAG}-x86_64-apple-darwin-install_only_stripped.tar.gz",
        "c6383b7e07bfda82bde259e716b1a66b57e794601bc883c4a60a14d5685fa995",
    ),
}


def _normalize_darwin_arch(arch: str) -> str:
    lowered = (arch or "").strip().lower()
    if lowered in ("arm64", "aarch64"):
        return "aarch64"
    if lowered in ("amd64", "x86_64", "x64"):
        return "x86_64"
    raise ValueError(f"Unsupported macOS architecture: {arch!r}")


def _sha256_file(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _setup_darwin_python(target_path: Path, arch: str) -> None:
    norm_arch = _normalize_darwin_arch(arch)
    asset_name, expected_sha256 = PBS_DARWIN_ASSETS[norm_arch]
    url = (
        f"https://github.com/astral-sh/python-build-standalone/releases/download/"
        f"{PBS_TAG}/{asset_name.replace('+', '%2B')}"
    )
    target_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="maafgo-pbs-") as tmp_dir:
        tmp = Path(tmp_dir)
        archive = tmp / asset_name
        print(f"Downloading standalone Python {PBS_PYTHON_VERSION} ({norm_arch}) from {url}...")
        urllib.request.urlretrieve(url, archive)

        actual_sha256 = _sha256_file(archive)
        if actual_sha256 != expected_sha256:
            raise RuntimeError(
                f"SHA-256 mismatch for {asset_name}: expected {expected_sha256}, got {actual_sha256}"
            )

        extract_root = tmp / "extracted"
        extract_root.mkdir()
        print("Extracting standalone Python...")
        with tarfile.open(archive, "r:gz") as tar:
            try:
                tar.extractall(extract_root, filter="tar")
            except TypeError:
                tar.extractall(extract_root)

        extracted_python = extract_root / "python"
        if not (extracted_python / "bin" / "python3").exists():
            raise RuntimeError(f"Archive {asset_name} did not contain python/bin/python3")

        if target_path.exists():
            shutil.rmtree(target_path)
        shutil.move(str(extracted_python), str(target_path))

    print(
        f"Standalone macOS Python {PBS_PYTHON_VERSION} ({norm_arch}) setup complete at {target_path}. "
        f"Run '{target_path}/bin/python3 -m pip install -r requirements.txt'."
    )


def _setup_windows_python(target_path: Path, arch: str, version: str) -> None:
    target_path.mkdir(parents=True, exist_ok=True)

    print(f"Setting up embedded Python {version} ({arch}) in {target_path}...")

    zip_name = f"python-{version}-embed-{arch}.zip"
    url = f"https://www.python.org/ftp/python/{version}/{zip_name}"
    zip_path = target_path / zip_name

    if not zip_path.exists():
        print(f"Downloading from {url}...")
        urllib.request.urlretrieve(url, zip_path)

    print("Extracting...")
    with zipfile.ZipFile(zip_path, "r") as zip_ref:
        zip_ref.extractall(target_path)
    zip_path.unlink()

    pth_files = list(target_path.glob("python*._pth"))
    if pth_files:
        pth_file = pth_files[0]
        content = pth_file.read_text(encoding="utf-8")
        content = content.replace("#import site", "import site")
        for p in (".", "Lib", "Lib\\site-packages"):
            if p not in content.splitlines():
                content += f"\n{p}"
        pth_file.write_text(content, encoding="utf-8")
        print(f"Configured {pth_file.name}")

    get_pip_script = target_path / "get-pip.py"
    if not get_pip_script.exists():
        print("Downloading get-pip.py for later use...")
        urllib.request.urlretrieve("https://bootstrap.pypa.io/get-pip.py", get_pip_script)

    print("Embedded Python setup complete. Please run 'python.exe get-pip.py' to install pip.")


def setup_embed_python(target_dir, arch="amd64", version="3.12.10", platform=None):
    """下载并配置便携 Python 环境（Windows embed / macOS python-build-standalone）。"""
    target_path = Path(target_dir)
    target_platform = platform or sys.platform
    if target_platform == "darwin":
        _setup_darwin_python(target_path, arch)
    elif target_platform == "win32":
        _setup_windows_python(target_path, arch, version)
    else:
        raise RuntimeError(f"Unsupported platform for portable Python setup: {target_platform}")


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "install/python"
    default_arch = "arm64" if sys.platform == "darwin" else "amd64"
    arch = sys.argv[2] if len(sys.argv) > 2 else default_arch
    setup_embed_python(target, arch)
