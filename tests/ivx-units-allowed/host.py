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
        for package in packages:
            subprocess.run(f"rpm2cpio {package} | cpio -idum --quiet", shell=True, cwd=self.top / "image", check=True, capture_output=True)
        return self.ask("--base", root / "var/lib/rpm/rpmdb.sqlite", "--root", self.top / "image", "--layer", self.top / "layer", *more)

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
        said = self.ask("--base", self.top / "root/var/lib/rpm/rpmdb.sqlite", "--root", self.top / "image", "--layer", self.top / "layer")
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
        self.package("ivx-d", {folder + "d@.service": ASKED, folder + "d.socket": SOCKET})
        for path, said in (("d@.service.d/1.conf", "[Service]\nUser=agl\n"), ("d.socket.d/1.conf", "[Socket]\nAccept=no\n"), ("d@one.service.d/1.conf", "[Service]\nDynamicUser=yes\n")):
            other = self.package("ivx-e", {folder + path: said})      # another package's drop-in
            shutil.rmtree(self.top / "src-ivx-e")
            self.assertEqual(self.bundle()[0], 1, path)
            other.unlink()
        self.assertEqual(self.bundle()[0], 0)
        shutil.rmtree(self.top / "src-ivx-d")
        self.package("ivx-d", {folder + "d@.service": ASKED})
        self.assertEqual(self.bundle()[0], 1)

    def test_a_drop_in_that_changes_what_the_entry_says_is_refused(self):
        self.list.write_text("ivx-unit ivx-unit.service oneshot | its pack | stays\n")
        ours = self.package("ivx-unit", {"usr/lib/systemd/system/ivx-unit.service": ONCE})
        simple, etc = "[Service]\nType=simple\n", self.top / "image/etc/systemd/system"
        self.assertEqual(self.base(ours)[0], 0)
        for folder in (self.image / "ivx-unit.service.d", etc / "ivx-unit.service.d", self.image / "ivx-.service.d", etc / "service.d"):
            folder.mkdir(parents=True)
            (folder / "50-x.conf").write_text(simple)
            code, said = self.base(ours)
            self.assertEqual(code, 1, folder)
            self.assertIn("NOT A ONE-SHOT: ivx-unit ivx-unit.service", said)
            shutil.rmtree(folder)
        low, high = self.image / "ivx-unit.service.d", etc / "ivx-unit.service.d"
        low.mkdir()
        high.mkdir()
        (low / "50-x.conf").write_text(simple)
        (high / "50-x.conf").symlink_to("/dev/null")      # /etc's file of the same name stands in for it
        self.assertEqual(self.base(ours)[0], 0)
        (high / "50-x.conf").unlink()
        (high / "60-y.conf").write_text("[Service]\nType=oneshot\n")      # the last name wins
        self.assertEqual(self.base(ours)[0], 0)
        (high / "60-y.conf").write_text("[Unit]\nType=oneshot\n# Type=oneshot\n")      # not in its section
        self.assertEqual(self.base(ours)[0], 1)

    def test_a_whole_unit_in_etc_stands_in_for_the_packages_own(self):
        self.list.write_text("ivx-unit ivx-unit.service oneshot | its pack | stays\n")
        lib, etc = "usr/lib/systemd/system/ivx-unit.service", "etc/systemd/system/ivx-unit.service"
        self.package("ivx-unit", {lib: ONCE, etc: ONCE})
        self.assertEqual(self.bundle(), (0, "units of ours: 2, faults: 0\n"))
        self.package("ivx-unit", {lib: ONCE, etc: "[Service]\nType=simple\nExecStart=/bin/true\n"})
        code, said = self.bundle()
        self.assertEqual(code, 1, said)
        self.assertEqual(said.count("NOT A ONE-SHOT: ivx-unit ivx-unit.service"), 2, said)      # also the one in /usr/lib: the car does not run it
        self.package("ivx-unit", {lib: STAYS, etc: ONCE})      # and the other way round, what the car runs is one
        self.assertEqual(self.bundle()[0], 0)

    def test_a_bundles_drop_in_on_a_unit_of_the_base_is_seen(self):
        self.list.write_text("ivx-unit ivx-unit.service oneshot | its pack | stays\n")
        ours = self.package("ivx-unit", {"usr/lib/systemd/system/ivx-unit.service": ONCE})
        self.package("ivx-e", {"usr/lib/systemd/system/ivx-unit.service.d/1.conf": "[Service]\nType=simple\n"})
        away = shutil.move(ours, self.top)
        self.assertEqual(self.base(away)[0], 0)
        self.assertEqual(self.base(away, more=("--bundle", self.rpms))[0], 1)

    def test_text_changed_after_its_package_is_seen(self):
        self.list.write_text("ivx-unit ivx-unit.service oneshot | its pack | stays\n")
        ours = self.package("ivx-unit", {"usr/lib/systemd/system/ivx-unit.service": ONCE})
        self.assertEqual(self.base(ours)[0], 0)
        (self.image / "ivx-unit.service").write_text(STAYS)
        said = self.ask("--base", self.top / "root/var/lib/rpm/rpmdb.sqlite", "--root", self.top / "image", "--layer", self.top / "layer")
        self.assertEqual(said[0], 1, said)

    def test_the_shell_starts_no_features_backend(self):
        self.list.write_text("ivx-system-ui ivx-system-ui.service tree | not moved yet | step 6\n")
        folder, says, start = "usr/lib/systemd/system/ivx-system-ui.service", "x --sitl: this build has no radio feature x", "[Service]\nExecStart=/usr/bin/ivx-system-ui"
        triple, persona = " /a.so /b /c.json", " --persona /usr/share/n.json"

        def ask(args="", program=says, drop=None, unit=folder):
            for package in self.rpms.glob("*.rpm"):
                package.unlink()
            shutil.rmtree(self.top / "src-ivx-system-ui", ignore_errors=True)
            shutil.rmtree(self.top / "src-ivx-e", ignore_errors=True)
            self.package("ivx-system-ui", {unit: start + args + "\n", "usr/bin/ivx-system-ui": program})
            if drop is not None:
                self.package("ivx-e", {folder + ".d/1.conf": f"[Service]\n{drop}\n"})
            return self.bundle()

        reset = "ExecStart=\nExecStart=/usr/bin/ivx-system-ui"
        for fine in (ask(), ask(persona), ask(persona + " --kept /k"), ask(triple, drop=reset + persona)):
            self.assertEqual(fine[0], 0, fine)
        for bad in (ask(triple), ask(persona + triple), ask(" --sitl"), ask(" $MORE"), ask(" --persona"), ask(drop=reset + triple),
                    ask(drop="ExecStart=\nExecStart=/bin/sh -c '/usr/bin/ivx-system-ui /a.so /b /c.json'"), ask(program="Radio.Snapshot"), ask(drop="ExecStart=\nExecStart=/bin/true")):
            self.assertEqual(bad[0], 1, bad)
            self.assertIn("FEATURE BACKENDS", bad[1])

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
