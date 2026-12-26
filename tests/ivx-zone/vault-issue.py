"""A board's certificate as ground-station's vault issues it: its own code (vault/gs_vault/certs.py, issue(), the role
"rig", no end), with this test's CA standing in for a fleet's. The tests run it with a Python that has `cryptography`.

    python vault-issue.py GROUND_STATION CA_KEY CA_CRT CSR UNIT OUT
"""
import pathlib
import sys

gs, ca_key, ca_crt, csr, unit, out = sys.argv[1:]
sys.path.insert(0, str(pathlib.Path(gs) / "vault"))
from cryptography import x509  # noqa: E402
from cryptography.hazmat.primitives import serialization  # noqa: E402
from gs_vault import certs  # noqa: E402

key = serialization.load_pem_private_key(pathlib.Path(ca_key).read_bytes(), password=None)
ca = x509.load_pem_x509_certificate(pathlib.Path(ca_crt).read_bytes())
certs._private_ca = lambda fleet: (key, ca)      # the fleet's CA of the vault's store: this test's
pathlib.Path(out).write_text(certs.issue("test", unit, "rig", pathlib.Path(csr).read_text(), days=None)["cert_pem"])
