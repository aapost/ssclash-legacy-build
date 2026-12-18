import importlib.util
import pathlib
import tempfile
import unittest
import tarfile
import subprocess
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("builder", ROOT / "scripts/build.py")
b = importlib.util.module_from_spec(spec)
spec.loader.exec_module(b)

def entry(name, content, mode=0o644):
    m = tarfile.TarInfo(name)
    m.mode = mode
    return m, content

class BuildTest(unittest.TestCase):
    def fixture(self, folder, kind):
        data = b.write_tar([
            entry("./"+b.RULES, b"""'use strict';
async function handleSave(filename) {
    try {
        await fs.write(filename, 'x');
        ui.addNotification(null, E('p', _('List "%s" saved successfully.').format(filename)), 'success');
    } catch(e) {}
}
"""),
            entry("./opt/clash/config.yaml", b"secret: test\n"),
            entry("./etc/init.d/clash", b"#!/bin/sh\n", 0o755),
            entry("./opt/clash/bin/clash-rules", b"#!/bin/sh\n", 0o755),
            entry("./etc/hotplug.d/iface/40-clash", b"#!/bin/sh\n", 0o755),
        ])
        control = b.write_tar([
            entry("./control", b"Package: luci-app-ssclash\nVersion: 4.7.1-r1\nArchitecture: all\nInstalled-Size: 1024\nDepends: luci-base, curl\n"),
            entry("./conffiles", b"/opt/clash/config.yaml\n"),
            entry("./postinst", b"#!/bin/sh\nexit 0\n", 0o755),
            entry("./postrm", b"#!/bin/sh\nexit 0\n", 0o755),
        ])
        parts = {"debian-binary": b"2.0\n", "control.tar.gz": control, "data.tar.gz": data}
        p = folder / "original.ipk"
        b.write_ipk(p, kind, [entry("./"+n,v) for n,v in parts.items()], parts)
        return p

    def test_tar_and_ar(self):
        for kind in ["tar","ar"]:
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as td:
                folder = pathlib.Path(td)
                p = self.fixture(folder, kind)
                with patch.object(b, "patch_shell", side_effect=lambda name,data: data), patch.object(b,"patch_postrm",side_effect=lambda data:data):
                    output = b.build(p, folder / "dist", verify=False)
                _, _, rebuilt = b.read_ipk(output)
                data = b.read_tar(rebuilt["data.tar.gz"])
                control = b.read_tar(rebuilt["control.tar.gz"])
                self.assertIn(b"legacyRefreshLocalProviders", b.member(data,b.RULES))
                self.assertEqual(b.member(data,"opt/clash/config.yaml"), b"secret: test\n")
                self.assertIn(b"Version: 4.7.1-r4", b.member(control,"control"))
                self.assertEqual(b.member(control,"conffiles"),b"/opt/clash/config.yaml\n")
                self.assertEqual(b.member(data,"opt/clash/bin/clash-rules"),b"#!/bin/sh\n")
                self.assertEqual(next(m.mode for m,v in data if b.path_name(m.name)==b.DIAG),0o755)
                digest = b.sha256(output.read_bytes())
                with patch.object(b, "patch_shell", side_effect=lambda name,data: data), patch.object(b,"patch_postrm",side_effect=lambda data:data):
                    b.build(p, folder / "dist", verify=False)
                self.assertEqual(digest,b.sha256(output.read_bytes()))

    def test_wrong_digest_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            folder = pathlib.Path(td)
            p = self.fixture(folder,"tar")
            with self.assertRaisesRegex(ValueError, "SHA256 mismatch"):
                b.build(p, folder / "dist")

    def test_shell_preimage_rejected(self):
        with self.assertRaisesRegex(ValueError, "Unexpected preimage SHA256"):
            b.patch_shell("opt/clash/bin/clash-rules", b"unexpected")

    def test_wrong_anchor_rejected(self):
        with self.assertRaisesRegex(ValueError,"refusing to patch"):
            b.patch_rules(b"unexpected content")

if __name__ == "__main__":
    unittest.main()
