#!/usr/bin/env python3
"""Export corresponding modified source with upstream GPL license for the built IPK."""
import argparse
import pathlib
import subprocess
import shutil
import tarfile
import tempfile
from build import UPSTREAM_COMMIT, RULES, patch_rules, VERSION, member, read_ipk, read_tar

def export(checkout, upstream_ipk, out):
    actual = subprocess.check_output(["git","-C",str(checkout),"rev-parse","HEAD"], text=True).strip()
    if actual != UPSTREAM_COMMIT:
        raise ValueError(f"Unexpected upstream commit: {actual}")
    package = pathlib.Path("luci-app-ssclash")
    rel = package / "rootfs" / RULES
    original = (checkout / rel).read_bytes()
    _, _, ipk = read_ipk(upstream_ipk)
    if original != member(read_tar(ipk["data.tar.gz"]), RULES):
        raise ValueError("Original rule editor differs between pinned release IPK and source commit")
    with tempfile.TemporaryDirectory() as temp:
        temp = pathlib.Path(temp)
        tree = temp / "SSClash-4.7.1-r2"
        tree.mkdir()
        raw = subprocess.check_output(["git","-C",str(checkout),"archive","--format=tar","HEAD"])
        import io
        with tarfile.open(fileobj=io.BytesIO(raw)) as t:
            t.extractall(tree, filter="data")
        (tree / rel).write_bytes(patch_rules(original))
        diag = tree / package / "rootfs/usr/sbin/ssclash-diagnostics"
        diag.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(pathlib.Path(__file__).with_name("ssclash-diagnostics"), diag)
        diag.chmod(0o755)
        make = tree / package / "Makefile"
        original_make = make.read_text()
        anchor = "\t$(INSTALL_BIN) ./rootfs/opt/clash/bin/clash-rules $(1)/opt/clash/bin/"
        assert original_make.count(anchor) == 1 and original_make.count("PKG_RELEASE:=1") == 1
        make.write_text(original_make.replace("PKG_RELEASE:=1","PKG_RELEASE:=2",1).replace(anchor,
            anchor + "\n\n\t$(INSTALL_DIR) $(1)/usr/sbin\n\t$(INSTALL_BIN) ./rootfs/usr/sbin/ssclash-diagnostics $(1)/usr/sbin/",1))
        (tree / "CUSTOM-CHANGES.md").write_text(
            "SSClash Legacy Custom v0.1\n\n"
            "Based on upstream v4.7.1, commit " + UPSTREAM_COMMIT + ".\n"
            "GPL-2.0-only; see LICENSE. Local ruleset live activation via loopback Mihomo API and read-only diagnostics. "
            "Install through an OpenWrt 24.10-compatible build system.\n")
        out.parent.mkdir(parents=True,exist_ok=True)
        with tarfile.open(out,"w:gz",format=tarfile.GNU_FORMAT) as arc:
            arc.add(tree,arcname=tree.name)

if __name__ == "__main__":
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("checkout",type=pathlib.Path)
    a.add_argument("ipk",type=pathlib.Path)
    a.add_argument("output",type=pathlib.Path)
    p=a.parse_args()
    export(p.checkout,p.ipk,p.output)
