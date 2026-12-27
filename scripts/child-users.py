"""The users that a child of Theia's supervisor may run as (ivx-docs, IVX-PLT-SUP), in the root of the rig's executor tree: run once at the
image's build (theia-rig's do_install), on the build host; nothing of it goes onto the unit.

    python3 child-users.py EXECUTOR_JSON USER...

Without the list the supervisor refuses every file of the tree that names a user.
"""
import json
import pathlib
import re
import sys


def main(path, users):
    p = pathlib.Path(path)
    tree = json.loads(p.read_text())
    wrong = [u for u in users if u == "root" or not re.fullmatch("[a-z][a-z0-9-]*", u)]
    if wrong:
        sys.exit(f"child-users: {' '.join(wrong)}: no user for a child. Nothing changed")
    if "child_users" in tree or not isinstance(tree.get("children"), list):
        sys.exit(f"child-users: {p.name} is no executor tree, or has the list already. Nothing changed")
    tree["child_users"] = users
    p.write_text(json.dumps(tree, indent=2) + "\n")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2:])
