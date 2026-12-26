"""scripts/ivx-close-unit against a stand-in unit: a container with systemd, OpenSSH and nftables, root's password empty,
as the test image keeps it. What it closes, what still enters, a restart, its own way back, and --undo.

    python3 host.py

Needs Docker, and the network once, to build the stand-in (Debian 12). Every container is removed at the end. The way
back is tried here before the script goes to any machine: the unit opens itself again two minutes after a closing that
the key could not confirm.
"""
import os
import pathlib
import subprocess
import sys
import tempfile
import time

HERE = pathlib.Path(__file__).resolve().parent
SCRIPT = HERE.parent.parent / "scripts/ivx-close-unit"
IMAGE = "ivx-close-test:2"
DOCKERFILE = """FROM debian:12
RUN apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends systemd systemd-sysv \\
    openssh-server nftables >/dev/null && rm -rf /var/lib/apt/lists/*
# root's empty password in sshd_config itself, after its Include, as the image's allow-empty-password does
RUN passwd -d root && printf 'PermitRootLogin yes\\nPermitEmptyPasswords yes\\nPasswordAuthentication yes\\n' \\
    >> /etc/ssh/sshd_config && systemctl enable ssh
STOPSIGNAL SIGRTMIN+3
CMD ["/sbin/init"]
"""
# systemd as the container's first process wants the cgroup tree writable; the container is bound in memory
RUN = ["docker", "run", "-d", "-t", "--memory", "512m", "--cap-add", "NET_ADMIN", "--cap-add", "SYS_ADMIN",
       "--security-opt", "apparmor=unconfined", "--cgroupns=host", "-v", "/sys/fs/cgroup:/sys/fs/cgroup:rw",
       "--tmpfs", "/run", "--tmpfs", "/run/lock"]
SSH = ["ssh", "-q", "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null", "-o", "BatchMode=yes",
       "-o", "ConnectTimeout=5"]


def sh(*args, **k):
    return subprocess.run([str(a) for a in args], capture_output=True, text=True, **k)


def main():
    wrong = 0

    def check(what, good, said=""):
        nonlocal wrong
        wrong += not good
        print(("PASS " if good else "FAIL ") + what + ("" if good else ": " + " ".join(str(said).split())[-400:]), flush=True)

    if sh("docker", "image", "inspect", IMAGE).returncode:
        with tempfile.TemporaryDirectory() as b:
            (pathlib.Path(b) / "Dockerfile").write_text(DOCKERFILE)
            built = sh("docker", "build", "--network", "host", "--memory", "2g", "-q", "-t", IMAGE, b)
            if built.returncode:
                sys.exit("the stand-in unit was not built: nothing was tested\n" + built.stderr[-800:])
    tag = f"ivxc-{os.getpid()}"
    made = []

    def container(name):
        cid = sh(*RUN, "--name", f"{tag}-{name}", IMAGE).stdout.strip()
        made.append(cid)
        for _ in range(60):
            if sh("docker", "exec", cid, "systemctl", "is-active", "ssh").stdout.strip() == "active":
                break
            time.sleep(1)
        return cid

    def address(cid):
        return sh("docker", "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}} {{.Gateway}}{{end}}", cid).stdout.split()

    try:
        with tempfile.TemporaryDirectory() as tmp:
            t = pathlib.Path(tmp)
            for k in ("key", "other"):
                sh("ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", f"a tester's {k}", "-f", t / k)
            unit, stranger = container("unit"), container("stranger")
            ip, gateway = address(unit)
            target = f"root@{ip}"

            def open_login(src=None):
                cmd = [*SSH, "-o", "PubkeyAuthentication=no", "-o", "PreferredAuthentications=none,password", target, "true"]
                return (sh(*cmd) if src is None else sh("docker", "exec", src, *cmd)).returncode == 0

            def with_key(key="key", src=None):
                cmd = [*SSH, "-o", "IdentitiesOnly=yes", "-o", "IdentityAgent=none", "-i",
                       ("/root/key" if src else t / key), target, "true"]
                return (sh(*cmd) if src is None else sh("docker", "exec", src, *cmd)).returncode == 0

            def close(*extra, key="key.pub"):
                return sh("sh", SCRIPT, "--key", t / key, "--from", f"{gateway}/32", *extra, target, timeout=180)

            def rules():
                return sh("docker", "exec", unit, "nft", "list", "tables").stdout

            # --- before: the test image's open login, from here and from another address
            check("before: the open login enters", open_login())
            check("before: from another address too", open_login(stranger))

            # --- what the script refuses to start with: nothing is changed
            for what, args in (("a private key as --key", ["--key", t / "key", "--from", f"{gateway}/32"]),
                               ("no network as --from", ["--key", t / "key.pub", "--from", "anywhere"])):
                done = sh("sh", SCRIPT, *args, target)
                check(f"refused, nothing changed: {what}", done.returncode == 2 and open_login() and "ivx_closed" not in rules(),
                      done.stderr)

            # --- the unit's host key: the zone's copy must be the key that answers
            sh("docker", "exec", unit, "sh", "-c", "mkdir -p /security-zone/certs && ssh-keygen -q -t ed25519 -N '' -f /tmp/other "
               "&& cp /tmp/other.pub /security-zone/certs/ssh_host_ed25519_key.pub")
            done = close()
            check("a unit that answers with another host key than its zone's: refused, nothing changed",
                  done.returncode == 1 and "another host key" in done.stderr and open_login() and "ivx_closed" not in rules(), done.stderr)
            sh("docker", "exec", unit, "cp", "/etc/ssh/ssh_host_ed25519_key.pub", "/security-zone/certs/ssh_host_ed25519_key.pub")

            # --- closed (the zone's host key is the one that answers)
            done = close()
            check("the script closes the unit and says so", done.returncode == 0 and "closed" in done.stdout, done.stdout + done.stderr)
            check("the open login is refused", not open_login())
            check("the key enters", with_key())
            check("another key is refused", not with_key("other"))
            sh("docker", "cp", t / "key", f"{stranger}:/root/key")
            sh("docker", "exec", stranger, "chmod", "600", "/root/key")
            check("from another address, port 22 is not reached even with the key", not with_key(src=stranger) and not open_login(stranger))
            check("its guard is stopped: the key confirmed the closing",
                  sh("docker", "exec", unit, "systemctl", "is-active", "ivx-closed-guard.timer").stdout.strip() != "active")
            cfg = sh("docker", "exec", unit, "sshd", "-T").stdout
            check("sshd's own word: no empty password, no password, keys only",
                  all(x in cfg.splitlines() for x in ("permitemptypasswords no", "passwordauthentication no",
                                                      "permitrootlogin without-password", "authenticationmethods publickey")),
                  [x for x in cfg.splitlines() if x.split()[0] in ("permitemptypasswords", "passwordauthentication", "permitrootlogin")])
            check("a second closing is refused: the open login no longer answers", close().returncode == 1)

            # --- a restart keeps it closed
            sh("docker", "restart", "-t", "5", unit)
            for _ in range(60):
                if sh("docker", "exec", unit, "systemctl", "is-active", "ssh").stdout.strip() == "active":
                    break
                time.sleep(1)
            check("after a restart: the open login is still refused, the key enters, the rule is back",
                  not open_login() and with_key() and "ivx_closed" in rules(), rules())
            check("after a restart: from another address, still not reached", not with_key(src=stranger))

            # --- --undo: the way back with the key
            done = close("--undo")
            check("--undo opens it again, and says so", done.returncode == 0 and "open again" in done.stdout, done.stdout + done.stderr)
            check("after --undo: the open login enters, from here and from another address", open_login() and open_login(stranger))
            left = sh("docker", "exec", unit, "sh", "-c",
                      "ls /etc/ssh/sshd_config.d/00-ivx-closed.conf /etc/ivx/closed.nft /etc/systemd/system/ivx-closed-fw.service "
                      "/etc/ssh/ivx-closed /etc/ivx/ivx-closed-undo.sh 2>/dev/null").stdout
            check("after --undo: nothing of the closing is left", not left.strip() and "ivx_closed" not in rules(), left + rules())

            # --- the unit's own way back: a closing the key cannot confirm is undone by the unit within two minutes
            (t / "wrong.pub").write_text((t / "key.pub").read_text())
            (t / "wrong").write_text((t / "other").read_text())
            (t / "wrong").chmod(0o600)
            t0 = time.time()
            done = close(key="wrong.pub")
            check("a key that does not enter: the script says the unit opens itself", done.returncode == 1 and "two minutes" in done.stderr,
                  done.stdout + done.stderr)
            check("... and meanwhile it is closed", not open_login())
            while time.time() - t0 < 150 and not open_login():
                time.sleep(5)
            check(f"... and the unit opened itself again ({int(time.time() - t0)} s)", open_login() and "ivx_closed" not in rules(), rules())
    finally:
        for cid in made:
            sh("docker", "rm", "-f", cid)
    print("ALL GOOD" if not wrong else f"{wrong} WRONG")
    return bool(wrong)


if __name__ == "__main__":
    sys.exit(main())
