"""What the tests of a unit need of its security zone: the key for the update server is made in it, at the first start, and stays there.

So a test reads the public half from the running unit and announces it (ivxemu.unit), and a signature with that key is made on the unit.
"""
import base64
import hashlib
import json
import pathlib
import subprocess
import time
import urllib.error
import urllib.request

PUBLIC = "/security-zone/certs/update.pub"
SIGN = ("OPENSSL_CONF=/etc/ivx/zone/openssl-mender-auth.cnf SOFTHSM2_CONF=/security-zone/tokens/mender-auth/softhsm2.conf "
        "openssl dgst -sha256 -sign 'pkcs11:token=mender-auth;object=update?pin-source=file:/security-zone/tokens/mender-auth/pin'")
# A private key for the server in a file, as before the zone; the client's store and the zone's list of what is public are looked at.
IN_A_FILE = "ls /var/lib/mender/mender-agent.pem 2>/dev/null; grep -l 'PRIVATE KEY' -r /var/lib/mender /security-zone/id /security-zone/certs /security-zone/trust 2>/dev/null; true"


def print_of(public_pem):
    return hashlib.sha256("".join(public_pem.split()).encode()).hexdigest()[:16]


def announce(g, server, unit, name, by="mender", new_key=False, seconds=240):
    """The unit's public half to the server, as soon as the unit has made it. Returns (its fingerprint, what the server says).

    new_key: the server has the unit with a former key; then the unit must have asked with the new one, and that is waited for."""
    end, last = time.monotonic() + seconds, "no answer"
    while time.monotonic() < end:
        try:
            code, public = g.ssh(f"cat {PUBLIC}", timeout=10)
            if code == 0 and public.strip():
                told = unit.register_gs(name, public) if by != "mender" and not new_key else unit.register(server, name, public, new_key=new_key)
                return print_of(public), told
            last = "it has no public half yet"
        except (RuntimeError, ValueError, OSError, subprocess.TimeoutExpired) as e:
            last = str(e)[-300:]
        time.sleep(1)
    raise RuntimeError(f"{name}: not announced within {seconds} s: {last}")


def one_key(server, ident, mine):
    """The server lets the unit in with this key and with no other; former ones may be there, refused."""
    sets = server.find(device_id=ident)[0]["auth_sets"]
    return [print_of(s["pubkey"]) for s in sets if s["status"] != "rejected"] == [mine] and [s["status"] for s in sets].count("accepted") == 1


def under_another_name(g, server, ident, dev):
    """The unit g asks the server under another unit's name, signed in its own zone. Returns (the answer's code, whether the server had
    taken the signature): it answers 401 to a bad signature too, but keeps a request only when the signature was right."""
    public = g.must(f"cat {PUBLIC}") + "\n"
    body = json.dumps({"id_data": json.dumps({"device_id": ident}), "pubkey": public, "tenant_token": ""}).encode()
    sign = "".join(g.must(f"echo {base64.b64encode(body).decode()} | base64 -d | {SIGN} | base64").split())
    try:
        r = urllib.request.Request(server.url + "/api/devices/v1/authentication/auth_requests", data=body, method="POST",
                                   headers={"Content-Type": "application/json", "X-MEN-Signature": sign})
        code = urllib.request.urlopen(r, context=server.ctx, timeout=30).status
    except urllib.error.HTTPError as e:
        code = e.code
    kept = [s for s in server.find(device_id=ident)[0]["auth_sets"] if s["status"] == "pending" and print_of(s["pubkey"]) == print_of(public)]
    for s in kept:                                                   # this one was ours
        server._req("DELETE", f"/api/management/v2/devauth/devices/{dev}/auth/{s['id']}")
    return code, bool(kept)


def given(folder, kind):
    """A bundle that was made and signed before (make_given.py): FOLDER/*-KIND.mender, and its list beside it. Returns (name, file, {package: version-release})."""
    f, = pathlib.Path(folder).glob(f"*-{kind}.mender")
    lines = [x.split() for x in f.with_suffix(".list").read_text().splitlines()]
    assert ["name", f.stem] in lines, f"{f.name} has the list of another"
    return f.stem, f, {x[1]: x[2] for x in lines if x[0] == "package"}


def clear(run, bad):
    """A run that ended well leaves no unit's private key behind: its cards and disks go. After a bad one they stay, to be read."""
    here = [*run.glob("**/*.wic"), *run.glob("**/disk.qcow2")]
    if bad:
        print("kept for reading, with the units' keys in them; delete them afterwards:", *here, flush=True)
        return
    for one in here:
        one.unlink()
