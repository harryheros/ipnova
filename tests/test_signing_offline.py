#!/usr/bin/env python3
"""The global dataset is signed (4.5.0).

The workflow signs dist-global/SHA256SUMS with IPNOVA_SIGNING_KEY (Ed25519,
OpenSSL) into SHA256SUMS.sig, base64, and checks the signature against
keys/ipnova-data.pub before publishing. GateNova carries the same public
key and takes country lists only with a good signature. Offline.
"""

import base64
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import build_global  # noqa: E402

WORKFLOW = (ROOT / ".github/workflows/update.yml").read_text()
PUB = ROOT / "keys/ipnova-data.pub"
# Ed25519 SubjectPublicKeyInfo: this prefix, then the 32-byte key.
ED25519_SPKI = bytes.fromhex("302a300506032b6570032100")
# Keys used while the signing was built, never for the published data.
DEV_KEYS = {"MCowBQYDK2VwAyEAEArEVpw5AOTcFB4aWgCqhbzsTmAXQdeqwoUwoEmz5lc="}


def test_the_public_key_is_ed25519_and_not_a_development_key():
    text = PUB.read_text()
    m = re.search(r"-----BEGIN PUBLIC KEY-----\s*(\S+)\s*-----END PUBLIC KEY-----", text)
    assert m, "keys/ipnova-data.pub is not a PEM public key"
    der = base64.b64decode(m.group(1))
    assert der.startswith(ED25519_SPKI) and len(der) == len(ED25519_SPKI) + 32
    assert m.group(1) not in DEV_KEYS, "keys/ipnova-data.pub is a development key"


def _step(name):
    i = WORKFLOW.index(f"- name: {name}")
    j = WORKFLOW.find("\n      - name:", i + 1)
    return WORKFLOW[i:j if j > 0 else None]


def test_the_workflow_signs_before_it_publishes():
    sign = _step("Sign global dataset")
    assert WORKFLOW.index("- name: Build global dataset") < WORKFLOW.index("- name: Sign global dataset") \
        < WORKFLOW.index("- name: Publish data branch")
    assert "secrets.IPNOVA_SIGNING_KEY" in sign
    assert "openssl pkeyutl -sign -rawin" in sign and "dist-global/SHA256SUMS" in sign
    assert "openssl pkeyutl -verify -pubin -inkey keys/ipnova-data.pub" in sign
    assert "dist-global/SHA256SUMS.sig" in sign
    # the key never reaches the log or the published files
    assert "echo \"$IPNOVA_SIGNING_KEY\"" not in sign and "dist-global/" not in sign.split("printf")[1].split("\n")[0]


@pytest.mark.skipif(shutil.which("openssl") is None, reason="needs openssl")
def test_the_signing_commands_round_trip():
    """The step's commands, run with a throwaway key, give a signature that
    verifies, and that fails once SHA256SUMS changes."""
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        key, pub = d / "k.pem", d / "k.pub"
        subprocess.run(["openssl", "genpkey", "-algorithm", "ed25519", "-out", key], check=True)
        subprocess.run(["openssl", "pkey", "-in", key, "-pubout", "-out", pub], check=True)
        sums = d / "SHA256SUMS"
        sums.write_text("abc  meta.json\n")
        raw = d / "sig.bin"
        subprocess.run(["openssl", "pkeyutl", "-sign", "-rawin", "-inkey", key, "-in", sums, "-out", raw], check=True)
        sig = base64.b64encode(raw.read_bytes()).decode()
        assert len(base64.b64decode(sig)) == 64
        ok = subprocess.run(["openssl", "pkeyutl", "-verify", "-pubin", "-inkey", pub, "-rawin",
                             "-in", sums, "-sigfile", raw], capture_output=True)
        assert ok.returncode == 0
        sums.write_text("abd  meta.json\n")
        bad = subprocess.run(["openssl", "pkeyutl", "-verify", "-pubin", "-inkey", pub, "-rawin",
                              "-in", sums, "-sigfile", raw], capture_output=True)
        assert bad.returncode != 0


def test_the_data_branch_readme_says_how_to_check():
    r = build_global.DATA_README
    assert "SHA256SUMS.sig" in r and "keys/ipnova-data.pub" in r and "openssl pkeyutl -verify" in r
