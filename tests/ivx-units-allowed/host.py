#!/usr/bin/env python3
"""INV-1's check, with planted faults: real packages, made here with rpmbuild. Needs rpm, rpmbuild, cpio."""
import pathlib
import shutil
import subprocess
import tempfile
import unittest

TOOL = pathlib.Path(__file__).resolve().parents[2] / "scripts/ivx-units-allowed"
STAYS = "[Service]\nExecStart=/bin/true\n"
ASKED = "[Service]\nExecStart=/bin/true\nStandardInput=socket\n"
SOCKET = "[Socket]\nListenStream=/run/x\nAccept=yes\n"
ONCE = "[Service]\nType=oneshot\nExecStart=/bin/true\n"


class Units(unittest.TestCase):
    def setUp(self):
        self.top = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.top)
        self.rpms = self.top / "rpms/noarch"
        self.rpms.mkdir(parents=True)
        self.image = self.top / "image/usr/lib/systemd/system"
        self.list = self.top / "units-allowed"
        self.list.write_text("ivx-a a.service tree | not moved yet | step 1\nivx-b b@.service oneshot | ends by itself | nothing\n")

    def package(self, name, files):
        """a package NAME with these files; the .rpm"""
        root = self.top / f"src-{name}"
        for path, said in files.items():
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            (root / path).write_text(said)
        spec = self.top / f"{name}.spec"
        spec.write_text(f"Name: {name}\nVersion: 1\nRelease: 1\nSummary: t\nLicense: MIT\nBuildArch: noarch\n%description\nt\n%install\nmkdir -p %{{buildroot}}\ncp -r {root}/. %{{buildroot}}/\n"
                        "%files\n" + "".join(f"/{path}\n" for path in files))
        subprocess.run(["rpmbuild", "-bb", "--quiet", "--define", f"_topdir {self.top}/b", "--define", f"_rpmdir {self.top}/rpms", str(spec)], check=True, capture_output=True)
        return self.rpms / f"{name}-1-1.noarch.rpm"

    def ask(self, *how):
        r = subprocess.run([str(TOOL), "--list", str(self.list), *map(str, how)], capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr

    def bundle(self):
        return self.ask("--bundle", self.rpms)

    def base(self, *packages, more=()):
        root = self.top / "root"
        shutil.rmtree(root, ignore_errors=True)
        root.mkdir()
        subprocess.run(["rpm", "--root", str(root), "--dbpath", "/var/lib/rpm", "--define", "_db_backend sqlite", "--justdb", "--nodeps", "--noscripts", "-i", *map(str, packages)], check=True, capture_output=True)
        layer = self.top / "layer/recipes/x"
        layer.mkdir(parents=True, exist_ok=True)
        (layer / "made-here_1.0.bb").touch()
        self.image.mkdir(parents=True, exist_ok=True)
        return self.ask("--base", root / "var/lib/rpm/rpmdb.sqlite", "--root", self.top / "image", "--rpms", self.top / "rpms", "--layer", self.top / "layer", *more)

    def test_allowed_ones_pass(self):
        self.package("ivx-a", {"usr/lib/systemd/system/a.service": STAYS})
        self.package("ivx-b", {"usr/lib/systemd/system/b@.service": ONCE, "usr/share/ivx/text": "x"})
        self.assertEqual(self.bundle(), (0, "units of ours: 2, faults: 0\n"))

    def test_a_planted_unit_is_refused(self):
        self.package("ivx-a", {"usr/lib/systemd/system/a.service": STAYS})
        self.package("openthing", {"usr/lib/systemd/system/planted.service": STAYS})
        code, said = self.bundle()
        self.assertEqual(code, 1, said)
        self.assertIn("NOT ALLOWED: openthing brings planted.service", said)

    def test_an_allowed_unit_in_another_package_is_refused(self):
        self.package("ivx-c", {"etc/systemd/system/a.service": STAYS})
        self.assertEqual(self.bundle()[0], 1)

    def test_a_oneshot_that_stays_is_refused(self):
        self.package("ivx-b", {"usr/lib/systemd/system/b@.service": STAYS})
        code, said = self.bundle()
        self.assertEqual(code, 1, said)
        self.assertIn("NOT A ONE-SHOT", said)

    def test_drop_ins_are_no_units(self):
        self.package("ivx-c", {"usr/lib/systemd/system/a.service.d/10.conf": STAYS})
        self.assertEqual(self.bundle()[0], 0)

    def test_a_base_ours_is_checked_theirs_is_not(self):
        theirs = self.package("connman", {"usr/lib/systemd/system/connman.service": STAYS})
        self.assertEqual(self.base(theirs), (0, "units of ours: 0, faults: 0\n"))
        for name, unit in (("ivx-c", "c"), ("made-here", "m"), ("bluez", "ivx-added")):      # by its name, by its recipe, by the unit's name
            ours = self.package(name, {f"usr/lib/systemd/system/{unit}.service": STAYS})
            code, said = self.base(theirs, ours)
            self.assertEqual(code, 1, said)
            self.assertIn(f"{name} brings {unit}.service", said)

    def test_a_unit_of_no_package_in_the_finished_image_is_refused(self):
        theirs = self.package("connman", {"usr/lib/systemd/system/connman.service": STAYS})
        etc = self.top / "image/etc/systemd/system"
        etc.mkdir(parents=True)
        self.image.mkdir(parents=True)
        (self.image / "connman.service").write_text(STAYS)      # its package has it
        (etc / "net.service").symlink_to("/usr/lib/systemd/system/connman.service")      # another name for it
        (etc / "off.service").symlink_to("/dev/null")
        self.assertEqual(self.base(theirs), (0, "units of ours: 0, faults: 0\n"))
        (etc / "planted.service").write_text(STAYS)
        code, said = self.base(theirs)
        self.assertEqual(code, 1, said)
        self.assertIn("NOT ALLOWED: (image) brings planted.service", said)
        (etc / "planted.service").unlink()
        (etc / "linked.service").symlink_to("/opt/x/linked.service")
        self.assertIn("(image) brings linked.service", self.base(theirs)[1])

    def test_an_image_without_its_folders_is_no_yes(self):
        theirs = self.package("connman", {"usr/lib/systemd/system/connman.service": STAYS})
        self.base(theirs)
        shutil.rmtree(self.top / "image")
        (self.top / "image").mkdir()
        said = self.ask("--base", self.top / "root/var/lib/rpm/rpmdb.sqlite", "--root", self.top / "image", "--rpms", self.top / "rpms", "--layer", self.top / "layer")
        self.assertEqual(said[0], 2, said)

    def test_a_layer_that_is_not_there_is_no_yes(self):
        theirs = self.package("connman", {"usr/lib/systemd/system/connman.service": STAYS})
        code, said = self.base(theirs, more=("--layer", self.top / "gone"))
        self.assertEqual(code, 2, said)

    def test_a_request_is_roots_and_behind_its_socket(self):
        self.list.write_text("ivx-d d@.service request | for one request | stays\n")
        folder = "usr/lib/systemd/system/"
        for unit, socket, code in ((ASKED, SOCKET, 0), (ASKED + "User=root\n", SOCKET, 0), (ASKED, SOCKET.replace("yes", "no"), 1), (ASKED + "User=agl\n", SOCKET, 1), (ASKED + "DynamicUser=yes\n", SOCKET, 1)):
            self.package("ivx-d", {folder + "d@.service": unit, folder + "d.socket": socket})
            self.assertEqual(self.bundle()[0], code, unit + socket)
        shutil.rmtree(self.top / "src-ivx-d")
        self.package("ivx-d", {folder + "d@.service": ASKED})
        self.assertEqual(self.bundle()[0], 1)

    def test_an_entry_whose_unit_has_gone_is_refused(self):
        self.package("ivx-a", {"usr/lib/systemd/system/a.service": STAYS})
        self.assertEqual(self.bundle()[0], 0)      # a bundle alone is not the whole of a car
        b = self.package("ivx-b", {"usr/lib/systemd/system/b@.service": ONCE})
        away = self.top / "base/noarch"
        away.mkdir(parents=True)
        shutil.move(b, away)
        shutil.copytree(away.parent, self.top / "rpms", dirs_exist_ok=True)
        code, said = self.base(away / b.name, more=("--bundle", self.rpms))
        self.assertEqual(code, 0, said)
        with self.list.open("a") as f:
            f.write("ivx-old old.service tree | not moved yet | step 2\n")
        code, said = self.base(away / b.name, more=("--bundle", self.rpms))
        self.assertEqual(code, 1, said)
        self.assertIn("GONE: ivx-old old.service", said)

    def test_what_cannot_be_read_is_no_yes(self):
        self.assertEqual(self.bundle()[0], 2)      # an empty folder
        self.package("ivx-a", {"usr/lib/systemd/system/a.service": STAYS})
        self.list.write_text("ivx-a a.service tree | no word of what removes it\n")
        self.assertEqual(self.bundle()[0], 2)


if __name__ == "__main__":
    unittest.main()
