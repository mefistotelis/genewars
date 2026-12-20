"""Never execute input files. Parse the same bytes we fingerprint."""
from hashlib import sha256
from pathlib import Path

from .addresses import require

PINS = {
    "gw.j": "824bcf84a6bff6f3b98ec8eb94e376b37ee55eb0a2fa1dbbb3d4a3b6f3249d1e",
    "gw.v11": "2a0a51a5a8170cb7555cc0a745c08ed371c1500503d5cec08d77190d39822a3f",
}


def read_input(key, path):
    path = Path(path).resolve(strict=True)
    require(path.is_file(), f"{key} must be a regular file")
    with path.open("rb") as stream:
        data = stream.read(8_388_609)
    require(len(data) <= 8_388_608, f"{key} exceeds 8 MiB")
    digest = sha256(data).hexdigest()
    if key in PINS:
        require(digest == PINS[key], f"{key} executable SHA-256 mismatch")
    return data, {"path": str(path), "sha256": digest, "size": len(data)}
