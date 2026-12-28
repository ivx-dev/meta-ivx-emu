"""Where Theia's own services write their logs, in the supervisor's tree: run once at the image's build (theia-rig's do_install), on the
build host; nothing of it goes onto the unit.

    python3 log-files.py EXECUTOR_JSON FOLDER

Theia's generator writes file:/tmp/theia/NAME.log for each: memory, gone with a restart. Here it is FOLDER/NAME.log, on the data
partition (ivx-log.conf). The log service asks the supervisor for these targets, so it follows the same files. A tree with a target of
another kind, or with none, is refused: a service would go on writing where nobody looks.
"""
import json
import pathlib
import re
import sys

WAS = re.compile(r"file:/tmp/theia/([a-z0-9_-]+\.log)")


def targets(tree):
    if isinstance(tree, dict):
        if "THEIA_LOGGER" in tree:
            yield tree
        for x in tree.values():
            yield from targets(x)
    elif isinstance(tree, list):
        for x in tree:
            yield from targets(x)


def main(path, folder):
    p = pathlib.Path(path)
    tree = json.loads(p.read_text())
    told = list(targets(tree))
    if not told:
        sys.exit(f"log-files: no service in {p.name} says where it logs. Nothing changed")
    for env in told:
        was = WAS.fullmatch(env["THEIA_LOGGER"])
        if not was:
            sys.exit(f"log-files: {env['THEIA_LOGGER']} is not as Theia's generator writes it. Nothing changed")
        env["THEIA_LOGGER"] = f"file:{folder}/{was[1]}"
    p.write_text(json.dumps(tree, indent=2) + "\n")


if __name__ == "__main__":
    if len(sys.argv) != 3 or not sys.argv[2].startswith("/"):
        sys.exit(__doc__)
    main(*sys.argv[1:])
