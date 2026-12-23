"""Safety guards for read-only raw sources, frozen releases, and atomic output writes."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import tempfile

PROTECTED_RELEASE_NAMES = frozenset({"v1.0", "v2.0", "v3.0"})


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _is_within(child: Path, parent: Path) -> bool:
    try:
        child.relative_to(parent)
        return True
    except ValueError:
        return False


def ensure_safe_output_dir(
    out_dir: Path,
    *,
    raw_root: Path | None = None,
    protected_dirs: tuple[Path, ...] = (),
) -> Path:
    """Resolve symlinks and reject output directories inside raw roots or frozen releases."""
    resolved = out_dir.resolve()

    if raw_root is not None:
        raw_resolved = raw_root.resolve()
        if resolved == raw_resolved or _is_within(resolved, raw_resolved):
            raise ValueError(
                f"Refusing to write inside read-only raw root: {out_dir} -> {resolved}"
            )

    parts = resolved.parts
    for idx in range(len(parts) - 1):
        if parts[idx] == "manifests" and parts[idx + 1] in PROTECTED_RELEASE_NAMES:
            raise ValueError(
                f"Refusing to write inside frozen release directory: {out_dir} -> {resolved}"
            )

    for prot in protected_dirs:
        prot_resolved = prot.resolve()
        if resolved == prot_resolved or _is_within(resolved, prot_resolved):
            raise ValueError(
                f"Refusing to write inside protected directory {prot_resolved}: {out_dir} -> {resolved}"
            )

    return resolved


def write_verified_bytes(path: Path, data: bytes) -> str:
    """Atomically write bytes, reusing identical existing files and refusing differing overwrites."""
    digest = sha256_bytes(data)
    if path.exists():
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Refusing to overwrite non-regular output path: {path}")
        existing_digest = sha256_file(path)
        if existing_digest != digest:
            raise FileExistsError(
                f"Refusing to overwrite differing file {path} "
                f"(existing sha256={existing_digest[:12]}, new={digest[:12]}). "
                "Write to a new candidate version directory instead."
            )
        return digest

    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise
    return digest


def write_verified_text(path: Path, text: str, encoding: str = "utf-8") -> str:
    return write_verified_bytes(path, text.encode(encoding))
