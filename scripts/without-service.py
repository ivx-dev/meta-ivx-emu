"""A service of Theia's that IVX has no use for, out of the rig's executor tree: run once at the image's build (theia-rig's do_install).

    python3 without-service.py EXECUTOR_JSON NAME...

rds, the shared memory transport, is one: no program of IVX's uses it, and without iceoryx's own daemon in the image it only says at each
start that there is none. Its program stays in Theia's package. A name that is not there just once as a service is refused.
"""
import json
import pathlib
import sys


def places(node, name):
    for x in node.get("children", []):
        if x.get("name") == name and "start_cmd" in x:
            yield node["children"], x
        yield from places(x, name)


def main(path, *names):
    p = pathlib.Path(path)
    tree = json.loads(p.read_text())
    for name in names:
        there = list(places(tree, name))
        if len(there) != 1:
            sys.exit(f"without-service: {len(there)} services named {name} in {p.name}, not one. Nothing changed")
        there[0][0].remove(there[0][1])
    p.write_text(json.dumps(tree, indent=2) + "\n")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    main(*sys.argv[1:])
