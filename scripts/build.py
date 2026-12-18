#!/usr/bin/env python3
"""Repack pinned upstream OpenWrt IPK, changing only the intended payload and metadata."""
import argparse
import copy
import difflib
import gzip
import hashlib
import io
import json
import pathlib
import re
import subprocess
import tarfile
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
UPSTREAM_VERSION = "4.7.1-r1"
VERSION = "4.7.1-r5"
UPSTREAM_SHA256 = "b61c19cd752013208e50107359ad782560b46e554045985e7a2cc3e0182d11f5"
UPSTREAM_URL = "https://github.com/zerolabnet/SSClash/releases/download/v4.7.1/luci-app-ssclash_4.7.1-r1_all.ipk"
UPSTREAM_COMMIT = "4ee3075ad2b77b524e27b2444299635cddb30f9b"
RULES = "www/luci-static/resources/view/ssclash/rulesets.js"
DIAG = "usr/sbin/ssclash-diagnostics"
V6 = "usr/sbin/ssclash-v6"
POSTRM_SHA256 = "3c8e431dcc4b96fee8e0b10099d7bf0ff9146da8954de14bd2093f9865a125dd"
def patch_postrm(data):
    if sha256(data) != POSTRM_SHA256:
        raise ValueError("Unexpected postrm SHA256")
    anchor = b"#!/bin/sh\n"
    # Explicit early return only on upgrade; a real remove keeps upstream behavior.
    guard = b'# Package replacement is not uninstall: retain runtime data.\nif [ "${1:-}" = upgrade ] || [ "${PKG_UPGRADE:-0}" = 1 ] || [ "${PKG_UPGRADE:-}" = true ]; then exit 0; fi\n'
    out = data.replace(anchor,anchor+guard,1)
    subprocess.run(["sh","-n"],input=out,check=True)
    return out

V01_SHA256 = "891e09d9d6b48209e376e6d06f22d02a3869aa9bf4e1562111d1962b897cbf35"
SHELL_PATCHES = {
    "opt/clash/bin/clash-rules": "0f33ce64cbae56597404cef4a38aba478947c72249b2eb6cce095395917878bf",
    "etc/hotplug.d/iface/40-clash": "e739ed5130c12c7c7e80d2da5153c5a769e336cdf48d2720571e8291db60d658",
}
def patch_shell(name, original):
    if sha256(original) != SHELL_PATCHES[name]:
        raise ValueError(f"Unexpected preimage SHA256: {name}")
    with tempfile.TemporaryDirectory() as td:
        src = pathlib.Path(td) / "original"
        dest = pathlib.Path(td) / "patched"
        src.write_bytes(original)
        subprocess.run(["patch", "--batch", "--fuzz=0", "-o", str(dest), str(src),
                        str(ROOT / "patches" / (pathlib.Path(name).name + ".diff"))], check=True)
        changed = dest.read_bytes()
    subprocess.run(["sh", "-n"], input=changed, check=True)
    return changed

EXPECTED = {"debian-binary", "control.tar.gz", "data.tar.gz"}


def sha256(b):
    return hashlib.sha256(b).hexdigest()


def path_name(name):
    return name[2:] if name.startswith("./") else name


def read_tar(buf):
    with tarfile.open(fileobj=io.BytesIO(buf), mode="r:*") as tf:
        members = []
        for m in tf:
            content = tf.extractfile(m).read() if m.isfile() else None
            members.append((m, content))
        return members


def write_tar(members):
    buf = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=buf, mtime=0, compresslevel=9) as gz:
        with tarfile.open(fileobj=gz, mode="w", format=tarfile.GNU_FORMAT) as tf:
            for original, data in members:
                m = copy.copy(original)
                m.pax_headers = dict(m.pax_headers)
                for key in ("size", "mtime", "atime", "ctime"):
                    m.pax_headers.pop(key, None)
                if data is not None:
                    m.size = len(data)
                tf.addfile(m, io.BytesIO(data) if data is not None else None)
    return buf.getvalue()


def member(members, name):
    matches = [(m, b) for m, b in members if path_name(m.name) == name]
    if len(matches) != 1 or matches[0][1] is None:
        raise ValueError(f"Expected one regular file: {name}")
    return matches[0][1]


def replace_member(members, name, data):
    member(members, name)
    return [(m, data if path_name(m.name) == name else b) for m, b in members]


def read_ipk(path):
    buf = path.read_bytes()
    if buf.startswith(b"!<arch>\n"):
        names = subprocess.check_output(["ar", "t", str(path)], text=True).splitlines()
        if len(names) != 3 or set(names) != EXPECTED:
            raise ValueError(f"Unexpected IPK ar members: {names}")
        return "ar", None, {n: subprocess.check_output(["ar", "p", str(path), n]) for n in names}
    outer = read_tar(buf)
    names = [path_name(m.name) for m, _ in outer if m.isfile()]
    if len(names) != 3 or set(names) != EXPECTED:
        raise ValueError(f"Unexpected IPK tar members: {names}")
    return "tar", outer, {n: member(outer, n) for n in EXPECTED}


def write_ipk(output, kind, outer, parts):
    if kind == "ar":
        with tempfile.TemporaryDirectory() as td:
            for n, data in parts.items():
                pathlib.Path(td, n).write_bytes(data)
            output.unlink(missing_ok=True)
            subprocess.run(["ar", "rcD", str(output), "debian-binary", "control.tar.gz", "data.tar.gz"],
                           cwd=td, check=True)
    else:
        output.write_bytes(write_tar([(m, parts.get(path_name(m.name), b)) for m, b in outer]))


def patch_rules(original):
    code = original.decode("utf-8")
    anchor = "async function handleSave(filename) {"
    notice = """        ui.addNotification(null, E('p', _('List "%s" saved successfully.').format(filename)), 'success');"""
    if code.count(anchor) != 1 or code.count(notice) != 1:
        raise ValueError("Upstream rulesets.js differs from audited v4.7.1; refusing to patch")
    helper = (ROOT / "patches/local-provider-refresh.js").read_text().rstrip()
    notification = (ROOT / "patches/save-notification.js").read_text().rstrip()
    code = code.replace(anchor, helper + "\n\n" + anchor, 1).replace(notice, notification, 1)
    return code.encode("utf-8")


def update_metadata(control, old_data, new_data, input_version=UPSTREAM_VERSION):
    text = member(control, "control").decode("utf-8")
    expected = {"Package": "luci-app-ssclash", "Version": input_version, "Architecture": "all"}
    for k, v in expected.items():
        if re.findall(rf"^{k}:\s*(.*)$", text, re.M) != [v]:
            raise ValueError(f"Unexpected {k} in package control")
    text = re.sub(r"^Version:.*$", "Version: " + VERSION, text, count=1, flags=re.M)
    # Installed-Size is byte-based for OpenWrt opkg. Preserve original packaging
    # convention (overhead, if any), adding just the size delta.
    delta = sum(len(b) for m, b in new_data if b is not None) - sum(len(b) for m,b in old_data if b is not None)
    text = re.sub(r"^Installed-Size: (\d+)$", lambda m: f"Installed-Size: {int(m[1])+delta}", text, flags=re.M)
    control = replace_member(control, "control", text.encode())
    md5 = [m for m,b in control if path_name(m.name) == "md5sums"]
    if md5:
        if len(md5) != 1:
            raise ValueError("Duplicate md5sums")
        md5text = "".join(f"{hashlib.md5(b).hexdigest()}  {path_name(m.name)}\n"
                          for m,b in new_data if b is not None)
        control = replace_member(control, "md5sums", md5text.encode())
    return control


def build(source, out_dir, verify=True, from_v01=False):
    if verify and sha256(source.read_bytes()) != (V01_SHA256 if from_v01 else UPSTREAM_SHA256):
        raise ValueError("Upstream SHA256 mismatch: refusing to build")
    kind, outer, parts = read_ipk(source)
    if parts["debian-binary"].strip() != b"2.0":
        raise ValueError("Unsupported IPK format")
    old_data = read_tar(parts["data.tar.gz"])
    old_control = read_tar(parts["control.tar.gz"])
    original = member(old_data, RULES)
    patched = original if from_v01 else patch_rules(original)
    data = replace_member(old_data, RULES, patched)
    for name in SHELL_PATCHES:
        data = replace_member(data, name, patch_shell(name, member(old_data, name)))
    if from_v01:
        data = replace_member(data, DIAG, (ROOT / "scripts/ssclash-diagnostics").read_bytes())
    else:
        if any(path_name(m.name) == DIAG for m,b in data):
            raise ValueError("Unexpected existing diagnostics file")
        prefix = "./" if any(m.name.startswith("./") for m,b in data) else ""
        m = tarfile.TarInfo(prefix + DIAG)
        m.mode = 0o755
        m.uid = m.gid = 0
        m.uname = m.gname = "root"
        m.mtime = 0
        data.append((m, (ROOT / "scripts/ssclash-diagnostics").read_bytes()))
    prefix = "./" if any(m.name.startswith("./") for m,b in data) else ""
    if any(path_name(m.name) == V6 for m,b in data): raise ValueError("unexpected IPv6 helper")
    m = tarfile.TarInfo(prefix + V6); m.mode=0o755; m.uid=m.gid=0; m.uname=m.gname="root"; m.mtime=0
    data.append((m,(ROOT/"scripts/ssclash-v6").read_bytes()))
    subprocess.run(["sh","-n"],input=member(data,V6),check=True)
    control = update_metadata(old_control, old_data, data, "4.7.1-r2" if from_v01 else UPSTREAM_VERSION)
    control = replace_member(control,"postrm",patch_postrm(member(old_control,"postrm")))
    parts["data.tar.gz"] = write_tar(data)
    parts["control.tar.gz"] = write_tar(control)
    out_dir.mkdir(parents=True, exist_ok=True)
    output = (out_dir / f"luci-app-ssclash_{VERSION}_all.ipk").resolve()
    write_ipk(output, kind, outer, parts)

    # Re-read output, verify all original payload files except intended patches
    # retain byte content, file modes, ownership and symlink targets.
    _, _, rebuilt = read_ipk(output)
    rebuilt_data = read_tar(rebuilt["data.tar.gz"])
    rebuilt_control = read_tar(rebuilt["control.tar.gz"])
    def identity(items, exclude):
        return {path_name(m.name): (b,m.type,m.mode,m.uid,m.gid,m.linkname)
                for m,b in items if path_name(m.name) not in exclude}
    if identity(old_data, {RULES, DIAG,V6, *SHELL_PATCHES}) != identity(rebuilt_data, {RULES, DIAG,V6, *SHELL_PATCHES}):
        raise ValueError("Unexpected payload changes")
    if identity(old_control, {"control", "md5sums","postrm"}) != identity(rebuilt_control, {"control","md5sums","postrm"}):
        raise ValueError("Unexpected maintainer script/conffile changes")
    if member(rebuilt_control,"postrm") != member(control,"postrm"): raise ValueError("postrm verification failed")
    if member(rebuilt_data,V6) != member(data,V6): raise ValueError("IPv6 helper verification failed")
    if member(rebuilt_data, RULES) != patched:
        raise ValueError("Patch verification failed")
    if member(rebuilt_data, DIAG) != (ROOT / "scripts/ssclash-diagnostics").read_bytes():
        raise ValueError("Diagnostics verification failed")
    subprocess.run(["node", "--check", "-"], input=patched, check=True)
    subprocess.run(["sh", "-n"], input=member(rebuilt_data, DIAG), check=True)
    for name in SHELL_PATCHES:
        if member(rebuilt_data, name) != member(data, name):
            raise ValueError(f"Patch verification failed for {name}")
        diff = "".join(difflib.unified_diff(member(old_data,name).decode().splitlines(True),
                   member(data,name).decode().splitlines(True), fromfile="input/"+name, tofile="custom/"+name))
        (out_dir / (pathlib.Path(name).name + ".diff")).write_text(diff)
    # Keep a source-level diff and verified hash alongside IPK.
    (out_dir / "postrm.diff").write_text("".join(difflib.unified_diff(member(old_control,"postrm").decode().splitlines(True),member(control,"postrm").decode().splitlines(True),fromfile="input/postrm",tofile="custom/postrm")))
    diff = "".join(difflib.unified_diff(original.decode().splitlines(True),
              patched.decode().splitlines(True), fromfile="upstream/" + RULES, tofile="custom/" + RULES))
    (out_dir / "rulesets.js.diff").write_text(diff)
    (out_dir / "SHA256SUMS").write_text(f"{sha256(output.read_bytes())}  {output.name}\n")
    (out_dir / "build-info.json").write_text(json.dumps({
        "project": "ssclash-legacy-build", "project_version": "v0.4",
        "upstream_url": UPSTREAM_URL, "upstream_commit": UPSTREAM_COMMIT,
        "original_upstream_ipk_sha256": UPSTREAM_SHA256, "input_ipk_sha256": sha256(source.read_bytes()), "input_version": "4.7.1-r2" if from_v01 else UPSTREAM_VERSION, "input_hash_verified": verify,
        "version": VERSION, "architecture": "all", "package_sha256": sha256(output.read_bytes()),
        "changes": [RULES, DIAG,V6, *SHELL_PATCHES,"postrm: guard upgrade", "control: Version, Installed-Size, md5sums if present"]
    }, indent=2) + "\n")
    print(output)
    return output


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("upstream", type=pathlib.Path)
    ap.add_argument("--out", type=pathlib.Path, default=ROOT / "dist")
    ap.add_argument("--from-v01", action="store_true", help="Use exact previously audited r2 IPK")
    args = ap.parse_args()
    build(args.upstream.resolve(), args.out.resolve(), from_v01=args.from_v01)
