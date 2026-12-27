"""com's TLS from the security zone, in com's entry of the rig's executor tree: run once at the image's build (theia-rig's
do_install), on the build host; nothing of it goes onto the unit.

    python3 com-zone-env.py EXECUTOR_JSON

Theia's supervisor sets a child's env from this entry just before it starts it (setenv, overwriting), so these reach com
alone and stand above what Theia's launcher (theia-run.sh) exports for every child:
  - the key file is the zone's URI form of Theia's key (pkcs11-provider's PEM: the key stays in the token);
  - the certificate is the one a station laid (or a far pack brought), the CA the fleet's, both in the zone;
  - OpenSSL loads pkcs11-provider for com alone, which reaches the token through the zone's p11-kit server;
  - com waits for both (needs_path): the zone lays the key at a car's first start, a station the certificate later. A car without them has
    every other service, and com as soon as they are there;
  - mutual TLS is required, so a key that does not load stops com and never opens a port in plaintext.
Exactly one entry named com is changed; none, or two, is refused.
"""
import json
import pathlib
import sys

COM_ENV = {
    "THEIA_COM_TLS_KEY": "/security-zone/certs/device.uri.pem",
    "THEIA_COM_TLS_CERT": "/security-zone/certs/device.crt",
    "THEIA_COM_TLS_CA": "/security-zone/trust/fleet-ca.crt",
    "THEIA_COM_TLS_REQUIRED": "1",
    "OPENSSL_CONF": "/etc/ivx/zone/openssl-com.cnf",
    "P11_KIT_SERVER_ADDRESS": "unix:path=/run/ivx-zone/theia.sock",
}


def entries(node, name):
    if isinstance(node, dict):
        if node.get("name") == name and "start_cmd" in node:
            yield node
        for v in node.values():
            yield from entries(v, name)
    elif isinstance(node, list):
        for v in node:
            yield from entries(v, name)


def main(path):
    p = pathlib.Path(path)
    tree = json.loads(p.read_text())
    found = list(entries(tree, "com"))
    if len(found) != 1:
        sys.exit(f"com-zone-env: {len(found)} entries named com in {p.name}, not one: nothing changed")
    found[0].setdefault("env", {}).update(COM_ENV)
    found[0]["needs_path"] = [COM_ENV["THEIA_COM_TLS_KEY"], COM_ENV["THEIA_COM_TLS_CERT"]]
    p.write_text(json.dumps(tree, indent=2) + "\n")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
