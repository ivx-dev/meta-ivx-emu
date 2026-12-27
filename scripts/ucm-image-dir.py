"""UCM's door to the board's own update (ivx-docs, IVX-PLT-UPD), in its parameters: run once at the image's build (theia-rig's do_install),
on the build host; nothing of it goes onto the unit.

    python3 ucm-image-dir.py UCM_JSON

Theia's own file says "": this board has no such door. Here it is the folder that ivx-update-modules makes (ivx-update.conf). A Theia whose
UCM does not know the parameter is refused: it would be laid, and the person's button would do nothing.
"""
import json
import pathlib
import sys

FOLDER = "/run/ivx-update"


def main(path):
    p = pathlib.Path(path)
    told = json.loads(p.read_text())
    node = told.get("nodes", {}).get("ucm_daemon", {})
    if "image_dir" not in node:
        sys.exit(f"ucm-image-dir: ucm_daemon has no image_dir in {p.name}: this Theia is older than UcmImageIf. Nothing changed")
    node["image_dir"] = FOLDER
    p.write_text(json.dumps(told, indent=2) + "\n")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
