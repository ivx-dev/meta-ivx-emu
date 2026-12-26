"""The bundles that the tests of a unit lay, made once and signed, for a machine that shall make none itself (--given of guest.py, two.py, bare.py).

    IVX_SIGN_BUNDLE=COMMAND python3 make_given.py PACKAGES OUT

PACKAGES: the folder of the whole first bundle, with its list `bundle`; its name is the start of all six names. OUT: a new folder. In it, a
.mender, its list and its sum for each: -unit all packages in a newer build; -two the same without the videos; -a to -d the four of bare.py:
Feeds in a newer build, Climate and Navigation gone, all again, Feeds that dies.
"""
import hashlib
import os
import pathlib
import shutil
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bare  # noqa: E402
import two  # noqa: E402

packages, out = (pathlib.Path(x).resolve() for x in sys.argv[1:])
assert os.environ.get("IVX_SIGN_BUNDLE"), "IVX_SIGN_BUNDLE: a unit takes no bundle that is not signed"
lines = [x.split() for x in (packages / "bundle").read_text().splitlines()]
name, theia, qt = (next(x[1] for x in lines if x[0] == k) for k in ("name", "theia", "qt"))
listed, work = {x[1]: x[2] for x in lines if x[0] == "package"}, out / "work"
b = two.G.Bundles(packages, work)
b.theia, b.qt = theia, qt
b.make(f"{name}-unit", "r1")
b.make(f"{name}-two", "r1", without=[two.GONE])
files = [b.artifact(f"{name}-{k}", "ivx-emu") for k in ("unit", "two")] + [f for _, _, f in bare.four(packages, work, name + "-", listed, theia, qt)]
for f in files:
    shutil.copy(work / f.stem / "bundle", out / f"{f.stem}.list")
    shutil.move(f, out / f.name)
    (out / f"{f.name}.sha256").write_text(f"{hashlib.sha256((out / f.name).read_bytes()).hexdigest()}  {f.name}\n")
    print(f.name, len(two.zone.given(out, f.stem.rpartition("-")[2])[2]), "packages", flush=True)
shutil.rmtree(work)
