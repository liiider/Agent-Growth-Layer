"""Create a Windows x64 offline kit from a trusted pip target and CPython's embedded zip."""

import argparse
import csv
import hashlib
from base64 import urlsafe_b64encode
from pathlib import Path, PureWindowsPath
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
EMBED_SHA256 = "4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3"
PUBLIC = {
    "config.json": "0ebd8f95ba337351e511bb04df1ed64bcb50f7a9fc2192dd62415a470fae42a8",
    "orders.json": "01c4bfa02ae03f071cd29724dedd22f92550ad93eb9cccacd7c3a535ec589c66",
}
FILES = (
    "LICENSE", "starter/__init__.py", "starter/__main__.py", "starter/demo.py",
    "starter/gateway.py", "starter/source.py", "starter/mcp.py", "scripts/verify_context.py",
    "research/context_assembly/bridge.py",
    *(f"research/handoff/{name}" for name in (
        "desk.py", "kernel.py", "shop.py", "orders.json", "receipts.json",
        "handbook.json", "expected.json", "table.json",
    )),
)
PATHS = (
    "python312.zip", ".", "packages", "packages/win32", "packages/win32/lib",
    "packages/pywin32_system32", "..",
)
DEVELOPMENT_DIRS = {
    "bin", "scripts", "test", "tests", "demos", "benchmarks", "examples", "pythonwin",
}


def public_sample(path: Path) -> bytes:
    """Never turn someone's edited enterprise configuration into a public download."""
    data = path.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(data).hexdigest() != PUBLIC[path.name]:
        raise ValueError("Use the original fictional order and configuration files.")
    return data


def dependencies(vendor: Path) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    for record in sorted(vendor.glob("*.dist-info/RECORD")):
        for name, stamp, _ in csv.reader(record.read_text(encoding="utf-8").splitlines()):
            path = PureWindowsPath(name)
            if path.anchor or ".." in path.parts or path.name in {"direct_url.json", "RECORD"}:
                continue
            if path.suffix.lower() in {".pyc", ".pth", ".chm", ".exe"}:
                continue
            if any(part.lower() in DEVELOPMENT_DIRS for part in path.parts[:-1]):
                continue
            local = vendor.joinpath(*path.parts).resolve()
            if not local.is_relative_to(vendor):
                raise ValueError("Untrusted package path.")
            content = local.read_bytes()
            sha = urlsafe_b64encode(hashlib.sha256(content).digest()).decode().rstrip("=")
            if stamp != "sha256=" + sha:
                raise ValueError(f"Verify the clean pip installation of {record.parent.name}.")
            files["runtime/packages/" + path.as_posix()] = content
    for package in ("agent_growth", "server", "mcp", "httpx", "pydantic"):
        if f"runtime/packages/{package}/__init__.py" not in files:
            raise ValueError(f"Missing dependency {package}.")
    return files


def bundle(embed: Path, vendor: Path, output: Path) -> None:
    if hashlib.sha256(embed.read_bytes()).hexdigest() != EMBED_SHA256:
        raise ValueError("Expected the original CPython 3.12.10 embedded amd64 archive.")
    files = {name: (ROOT / name).read_bytes() for name in FILES}
    for name in ("README.md", "index.html", "demo.cmd"):
        files[name] = (ROOT / "starter" / name).read_bytes()
    files["AGL-overview.pdf"] = (ROOT / "output/pdf/AGL-overview.pdf").read_bytes()
    files["demo.cmd"] = files["demo.cmd"].replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    for name in PUBLIC:
        files["starter/" + name] = public_sample(ROOT / "starter" / name)
    with ZipFile(embed) as runtime:
        for name in runtime.namelist():
            if name != "python312._pth":
                files["runtime/" + name] = runtime.read(name)
    files["runtime/python312._pth"] = ("\r\n".join(PATHS) + "\r\n").encode("ascii")
    files.update(dependencies(vendor.resolve()))
    manifest = "".join(
        f"{hashlib.sha256(data).hexdigest()}  {name}\n" for name, data in sorted(files.items())
    )
    files["SHA256SUMS.txt"] = manifest.encode("utf-8")
    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output, "x", compression=ZIP_DEFLATED) as out:
        for name, data in sorted(files.items()):
            out.writestr("AGL-Starter/" + name, data)
    print(output.name, len(files), "files", hashlib.sha256(output.read_bytes()).hexdigest())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("embed", "vendor", "output"):
        parser.add_argument("--" + flag, required=True, type=Path)
    bundle(**vars(parser.parse_args()))


if __name__ == "__main__":
    main()
