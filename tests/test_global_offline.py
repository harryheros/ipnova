"""Offline tests for scripts/build_global.py (no network)."""
from __future__ import annotations

import ipaddress
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for _p in (str(ROOT), str(ROOT / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import build_global as bg  # noqa: E402


def rir(registry: str, rows: list[str], serial: str = "20261102", end: str = "20261101") -> str:
    head = [f"2.3|{registry}|{serial}|{len(rows)}|19830101|{end}|+0000",
            f"{registry}|*|ipv4|*|{len(rows)}|summary"]
    return "\n".join(["# comment"] + head + rows) + "\n"


def fixtures() -> dict:
    return {
        "apnic": rir("apnic", [
            "apnic|AU|ipv4|1.0.0.0|256|20110811|assigned|A1",
            "apnic|CN|ipv4|1.0.1.0|256|20110414|allocated|A2",
            "apnic|AU|ipv4|1.1.0.0|768|20110811|allocated|A3",       # non power of two
            "apnic|AP|ipv4|1.2.0.0|256|20110811|allocated|A4",       # registry code kept
            "apnic|JP|ipv6|2001:200::|23|19990813|allocated|A5",
            "apnic|ZZ|ipv4|1.3.0.0|256|20110811|reserved|A6",        # skipped
            "apnic||ipv4|1.4.0.0|256||available|",                   # skipped
            "apnic|AU|asn|7545|1|20000101|allocated|A7",             # not an IP record
        ]),
        "arin": rir("arin", [
            "arin|US|ipv4|3.0.0.0|16777216|19880223|allocated|B1",
            "arin|US|ipv4|8.128.0.0|4194304|20181019|allocated|B2",  # stays US: registry data only
            "arin|CA|ipv4|24.0.0.0|65536|19950101|allocated|B3",
            "arin|US|ipv6|2600::|12|20060920|allocated|B4",
        ]),
        "ripencc": rir("ripencc", [
            "ripencc|DE|ipv4|5.0.0.0|65536|20100101|allocated|C1",
            "ripencc|EU|ipv4|5.1.0.0|65536|20100101|allocated|C2",
            "ripencc|NL|ipv4|24.0.128.0|256|20100101|assigned|C3",   # overlaps arin CA block
            "ripencc|DE|ipv6|2a00::|12|20050101|allocated|C4",
        ]),
        "lacnic": rir("lacnic", [
            "lacnic|BR|ipv4|177.0.0.0|1048576|20100101|allocated|D1",
            "lacnic|BR|ipv6|2804::|16|20100101|allocated|D2",
        ]),
        "afrinic": rir("afrinic", [
            "afrinic|ZA|ipv4|41.0.0.0|2097152|20050101|allocated|E1",
        ]),
    }


def test_parse_delegated():
    p, info = bg.parse_delegated(fixtures()["apnic"], "apnic")
    assert info["serial"] == "20261102"
    assert info["ipv4_records"] == 4 and info["ipv6_records"] == 1
    assert (int(ipaddress.IPv4Address("1.1.0.0")), int(ipaddress.IPv4Address("1.1.2.255")), "AU") in p["ipv4"]
    assert all(cc != "ZZ" for _, _, cc in p["ipv4"])


def test_make_exclusive_and_subtract():
    rows, conflicts = bg.make_exclusive([(0, 99, "A"), (50, 149, "B"), (10, 20, "C")])
    assert rows == [(0, 99, "A"), (100, 149, "B")] and conflicts == 2
    assert bg.subtract([(0, 99, "A")], [(10, 19), (50, 200)]) == [(0, 9, "A"), (20, 49, "A")]
    assert bg.merge([(5, 9), (0, 4), (20, 30), (25, 40)]) == [(0, 9), (20, 40)]


def test_build_countries_is_registry_only():
    """Every country, the seven Asia-Pacific regions included, is what the
    registries say: the BGP-refined regional lists (output/) never reach the
    global dataset, so it holds registry data only. Only IPNova's RFC 5737
    canaries are added, one per region."""
    parsed = [bg.parse_delegated(t, n)[0] for n, t in fixtures().items()]
    per, stats = bg.build_countries(parsed)
    assert [str(n) for n in per["CN"]["ipv4"]] == ["1.0.1.0/24", "192.0.2.240/29"]
    # the whole ARIN registration stays US; nothing is moved to SG
    assert [str(n) for n in per["US"]["ipv4"]] == ["3.0.0.0/8", "8.128.0.0/10"]
    assert [str(n) for n in per["SG"]["ipv4"]] == ["203.0.113.240/29"]
    assert [str(n) for n in per["AU"]["ipv4"]] == ["1.0.0.0/24", "1.1.0.0/23", "1.1.2.0/24"]
    assert "AP" in per and "EU" in per and "ZZ" not in per
    assert per["JP"]["ipv6"] == [ipaddress.ip_network("2001:200::/23")]
    # overlapping RIPE NL record inside the ARIN CA block is trimmed
    assert "NL" not in per and stats["conflicts_trimmed"]["ipv4"] == 1
    from regions import CANARY_CIDRS
    assert stats["canary_cidrs"] == CANARY_CIDRS
    assert "apac_ipv4_from_ipnova" not in stats


def test_build_reads_no_regional_lists():
    import inspect
    assert "regions_dir" not in inspect.signature(bg.build).parameters
    assert not hasattr(bg, "load_region_cidrs")
    src = (ROOT / "scripts" / "build_global.py").read_text(encoding="utf-8")
    assert "--regions-dir" not in src and "output/" not in src.split("DATA_README")[0]


def test_geoip_dat_roundtrip_and_protobuf():
    entries = {"cn": [ipaddress.ip_network("1.0.1.0/24")],
               "US": [ipaddress.ip_network("3.0.0.0/8"), ipaddress.ip_network("2600::/12")],
               "PRIVATE": [ipaddress.ip_network("10.0.0.0/8"), ipaddress.ip_network("fc00::/7")]}
    dat = bg.encode_geoip_dat(entries)
    back = bg.decode_geoip_dat(dat)
    assert list(back) == ["PRIVATE", "US", "CN"] or set(back) == {"PRIVATE", "US", "CN"}
    assert back["US"] == entries["US"] and back["CN"] == entries["cn"]
    # Independent check with the official protobuf runtime, if available.
    try:
        from google.protobuf import descriptor_pb2, descriptor_pool, message_factory
    except ImportError:
        return
    fdp = descriptor_pb2.FileDescriptorProto(name="geoip_test.proto", package="t", syntax="proto3")
    cidr = fdp.message_type.add(name="CIDR")
    cidr.field.add(name="ip", number=1, type=12, label=1)
    cidr.field.add(name="prefix", number=2, type=13, label=1)
    gi = fdp.message_type.add(name="GeoIP")
    gi.field.add(name="country_code", number=1, type=9, label=1)
    gi.field.add(name="cidr", number=2, type=11, label=3, type_name=".t.CIDR")
    gi.field.add(name="reverse_match", number=3, type=8, label=1)
    gl = fdp.message_type.add(name="GeoIPList")
    gl.field.add(name="entry", number=1, type=11, label=3, type_name=".t.GeoIP")
    pool = descriptor_pool.DescriptorPool()
    pool.Add(fdp)
    GeoIPList = message_factory.GetMessageClass(pool.FindMessageTypeByName("t.GeoIPList"))
    msg = GeoIPList()
    msg.ParseFromString(dat)
    got = {e.country_code: [str(ipaddress.ip_network((ipaddress.ip_address(c.ip), c.prefix))) for c in e.cidr]
           for e in msg.entry}
    assert got == {"CN": ["1.0.1.0/24"], "US": ["3.0.0.0/8", "2600::/12"],
                   "PRIVATE": ["10.0.0.0/8", "fc00::/7"]}
    assert msg.SerializeToString() == dat


def test_full_build_and_shrink_guard():
    try:
        import mmdb_writer  # noqa: F401
        import netaddr  # noqa: F401
    except ImportError:
        return  # CI installs both
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        out = d / "dist"
        meta = bg.build(out, None, False, texts=fixtures())
        assert "IPNova" not in meta["source"] and meta["meaning"] == "registration country, not geolocation"
        names = sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file())
        assert {"geoip.dat", "ipnova-global-country.mmdb", "meta.json", "SHA256SUMS",
                "README.md", "country/ipv4/US.txt", "country/ipv6/DE.txt"} <= set(names)
        dat = bg.decode_geoip_dat((out / "geoip.dat").read_bytes())
        assert "PRIVATE" in dat and "CN" in dat and "US" in dat
        assert meta["totals"]["countries"] == len(json.loads((out / "meta.json").read_text())["countries"])
        sums = (out / "SHA256SUMS").read_text().splitlines()
        assert len(sums) == len(names) - 1
        # shrink guard: half the addresses -> refused
        prev = json.loads(json.dumps(meta))
        prev["totals"]["ipv4_addresses"] *= 2
        try:
            bg.build(d / "dist2", prev, False, texts=fixtures())
        except bg.GlobalBuildError as e:
            assert "ipv4_addresses" in str(e)
        else:
            raise AssertionError("shrink guard did not trigger")
        bg.build(d / "dist3", prev, True, texts=fixtures())  # --allow-shrink


def test_rebuild_in_the_same_directory():
    """A country the new build does not have leaves no file behind, and the
    signature of the earlier build goes."""
    try:
        import maxminddb
        import mmdb_writer  # noqa: F401
        import netaddr  # noqa: F401
    except ImportError:
        return  # CI installs all three
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "dist"
        bg.build(out, None, False, texts=fixtures())
        assert (out / "country/ipv4/CA.txt").exists()
        (out / "SHA256SUMS.sig").write_text("signature of the first build")
        (out / "notes.txt").write_text("not ours")
        texts = fixtures()
        texts["arin"] = rir("arin", [r for r in texts["arin"].splitlines()
                                     if r.startswith("arin|") and "|CA|" not in r and "summary" not in r])
        meta = bg.build(out, None, False, texts=texts)
        assert "CA" not in meta["countries"] and "US" in meta["countries"]
        for fam in ("ipv4", "ipv6"):
            have = {p.stem for p in (out / "country" / fam).glob("*.txt")}
            assert have == {cc for cc, n in meta["countries"].items() if n[f"{fam}_cidrs"]}
        assert "CA.txt" not in (out / "SHA256SUMS").read_text()
        assert not (out / "SHA256SUMS.sig").exists() and (out / "notes.txt").exists()
        with maxminddb.open_database(str(out / "ipnova-global-country.mmdb")) as r:
            assert "refined" not in r.metadata().description["en"]   # registry data only since 4.3.0


def test_last_build_must_be_readable():
    """Without the last build's totals there is no shrink guard: that needs
    --allow-shrink, and is never what a damaged file leads to."""
    good = {"totals": {"countries": 239, "ipv4_addresses": 1, "ipv6_prefixes_48": 1}}
    built, saved = [], bg.build
    bg.build = lambda out, previous, allow: built.append(previous)
    try:
        with tempfile.TemporaryDirectory() as d:
            prev = Path(d) / "previous.json"
            args = ["--previous", str(prev), "--output", str(Path(d) / "dist")]
            for content in (None, "", "{", "{}", "[]", '{"totals": {}}',
                            '{"totals": {"countries": 239, "ipv4_addresses": 0, "ipv6_prefixes_48": 1}}'):
                if content is not None:
                    prev.write_text(content)
                assert bg.main(args) == 1 and not built, content
                assert bg.main([*args, "--allow-shrink"]) == 0 and built == [None], content
                built.clear()
            prev.write_text(json.dumps(good))
            assert bg.main(args) == 0 and built == [good]
    finally:
        bg.build = saved


def test_private_blocks_valid():
    for c in bg.PRIVATE_V4 + bg.PRIVATE_V6:
        ipaddress.ip_network(c)  # strict: raises on host bits


def test_private_matches_v2fly_and_excludes_public_carriers():
    v6 = {str(ipaddress.ip_network(c)) for c in bg.PRIVATE_V6}
    assert v6 == {"::/128", "::1/128", "fc00::/7", "fe80::/10", "ff00::/8"}
    nets = [ipaddress.ip_network(c) for c in bg.PRIVATE_V4 + bg.PRIVATE_V6]
    for public in ("8.8.8.8", "::ffff:8.8.8.8", "64:ff9b::808:808", "2001:4860:4860::8888"):
        a = ipaddress.ip_address(public)
        assert not any(a.version == n.version and a in n for n in nets), public


def test_fetch_registry_requires_md5():
    import hashlib
    body = b"2.3|apnic|x\n"
    good = hashlib.md5(body).hexdigest()

    def fake(responses):
        def _f(url, timeout=120, retries=3):
            r = responses[url]
            if isinstance(r, Exception):
                raise r
            return r
        return _f

    orig = bg.fetch_bytes
    try:
        bg.fetch_bytes = fake({"u": body, "u.md5": f"MD5 (x) = {good}".encode()})
        _, info = bg.fetch_registry("apnic", "u")
        assert info["md5"] == "ok"
        for md5 in (bg.GlobalBuildError("404"), b"no hash here", b"0" * 32):
            bg.fetch_bytes = fake({"u": body, "u.md5": md5})
            try:
                bg.fetch_registry("apnic", "u")
            except bg.GlobalBuildError:
                pass
            else:
                raise AssertionError(f"accepted bad checksum {md5!r}")
    finally:
        bg.fetch_bytes = orig


# ---------------------------------------------------------------- mirrors
#
# 2026-11-30: ftp.afrinic.net dropped every TLS connection ("EOF occurred in
# violation of protocol", three attempts) and the global build stopped,
# although RIPE NCC, APNIC and LACNIC all carry AFRINIC's file.

import datetime as _dt  # noqa: E402
import hashlib  # noqa: E402

TODAY = _dt.date(2026, 11, 30)
PRIMARY = "https://ftp.afrinic.net/pub/stats/afrinic/delegated-afrinic-extended-latest"
AT_RIPE = "https://ftp.ripe.net/pub/stats/afrinic/delegated-afrinic-extended-latest"
AT_APNIC = "https://ftp.apnic.net/stats/afrinic/delegated-afrinic-extended-latest"
AT_LACNIC = "https://ftp.lacnic.net/pub/stats/afrinic/delegated-afrinic-extended-latest"
TLS_EOF = bg.GlobalBuildError(
    f"download failed after 3 attempts: {PRIMARY} (<urlopen error [SSL: UNEXPECTED_EOF_WHILE_READING] "
    "EOF occurred in violation of protocol (_ssl.c:1035)>)")
ZA = ["afrinic|ZA|ipv4|41.0.0.0|2097152|20050101|allocated|E1"]


def served(url: str, text: str) -> dict:
    """A file and the MD5 file published next to it."""
    body = text.encode()
    md5 = hashlib.md5(body).hexdigest()
    return {url: body, url + ".md5": f"MD5 ({url.rsplit('/', 1)[1]}) = {md5}\n".encode()}


class Network:
    """Stands in for bg.fetch_bytes; records every URL asked for."""

    def __init__(self, files: dict):
        self.files, self.asked = files, []

    def __call__(self, url, timeout=120, retries=3):
        self.asked.append(url)
        r = self.files.get(url)
        if r is None:
            r = bg.GlobalBuildError(f"download failed after {retries} attempts: {url} (HTTP Error 404)")
        if isinstance(r, Exception):
            raise r
        return r

    def __enter__(self):
        self.saved = bg.fetch_bytes, dict(bg.MIN_IPV4_RECORDS)
        bg.fetch_bytes = self
        bg.MIN_IPV4_RECORDS.update({k: 1 for k in bg.MIN_IPV4_RECORDS})
        return self

    def __exit__(self, *exc):
        bg.fetch_bytes = self.saved[0]
        bg.MIN_IPV4_RECORDS.clear()
        bg.MIN_IPV4_RECORDS.update(self.saved[1])


def afrinic(serial="20261127", end="20261126", registry="afrinic") -> str:
    return rir(registry, ZA, serial=serial, end=end)


def test_unreachable_registry_is_taken_from_a_mirror():
    """The 11-30 failure: every registry answers except AFRINIC."""
    try:
        import mmdb_writer  # noqa: F401
        import netaddr  # noqa: F401
    except ImportError:
        return  # CI installs both
    today = _dt.datetime.now(_dt.timezone.utc).strftime("%Y%m%d")
    files = {}
    for name, text in fixtures().items():
        if name != "afrinic":
            files.update(served(bg.RIRS[name], text))
    files[PRIMARY] = TLS_EOF
    files.update(served(AT_RIPE, afrinic(serial=today, end=today)))
    with tempfile.TemporaryDirectory() as d, Network(files):
        d = Path(d)
        meta = bg.build(d / "dist", None, False)
        # The check against last week's copy is wired through: a published
        # AFRINIC file newer than the mirror's stops the build.
        prev = json.loads(json.dumps(meta))
        prev["sources"]["afrinic"].update(serial="20991231", enddate="20991230")
        try:
            bg.build(d / "dist2", prev, False)
        except bg.GlobalBuildError as e:
            assert "older than the copy published last time" in str(e)
        else:
            raise AssertionError("previous build's sources not used")
    src = meta["sources"]["afrinic"]
    assert src["url"] == AT_RIPE and src["mirror_of"] == PRIMARY and src["md5"] == "ok"
    assert "UNEXPECTED_EOF" in src["failed"][0] and "ftp.afrinic.net" in src["failed"][0]
    assert "ZA" in meta["countries"]
    assert all("mirror_of" not in meta["sources"][n] for n in bg.RIRS if n != "afrinic")


def test_the_registry_itself_comes_first():
    files = {**served(PRIMARY, afrinic()), **served(AT_RIPE, afrinic(serial="20261130"))}
    with Network(files) as net:
        _, info = bg.load_registry("afrinic", None, TODAY)
    assert info["url"] == PRIMARY and "mirror_of" not in info and "failed" not in info
    assert not [u for u in net.asked if "afrinic.net" not in u], net.asked


def test_the_registry_must_serve_its_own_file():
    files = {**served(PRIMARY, afrinic(registry="apnic")), **served(AT_RIPE, afrinic())}
    with Network(files):
        _, info = bg.load_registry("afrinic", None, TODAY)
    assert info["url"] == AT_RIPE and "'apnic'" in info["failed"][0]


def test_registry_serving_an_older_file():
    """A newer copy at a mirror is taken; without one the registry's own is
    used after all, so that a file it took back does not stop the build."""
    published = {"serial": "20261127", "enddate": "20261126"}
    old = served(PRIMARY, afrinic(serial="20261121", end="20261120"))
    with Network({**old, **served(AT_APNIC, afrinic())}):
        _, info = bg.load_registry("afrinic", published, TODAY)
    assert info["url"] == AT_APNIC and "older than the copy" in info["failed"][0]
    with Network({**old, **served(AT_RIPE, afrinic(serial="20261121", end="20261120"))}):
        parsed, info = bg.load_registry("afrinic", published, TODAY)
    assert info["url"] == PRIMARY and info["enddate"] == "20261120" and "mirror_of" not in info
    assert parsed["ipv4"]


def test_bad_checksum_at_the_registry_falls_back():
    files = {**served(PRIMARY, afrinic()), **served(AT_RIPE, afrinic())}
    files[PRIMARY + ".md5"] = b"MD5 (x) = " + b"0" * 32
    with Network(files):
        _, info = bg.load_registry("afrinic", None, TODAY)
    assert info["url"] == AT_RIPE and "MD5 mismatch" in info["failed"][0]


def test_mirror_checksum_comes_from_the_same_copy():
    """A copy is checked against the MD5 next to it, never another server's."""
    files = {**served(PRIMARY, afrinic()), **served(AT_APNIC, afrinic())}
    files[PRIMARY] = TLS_EOF                       # only the .md5 answers there,
    files[AT_RIPE] = afrinic().encode()            # and it matches RIPE's copy, which has no .md5
    files[AT_LACNIC] = afrinic().encode()
    files[AT_LACNIC + ".md5"] = served(AT_LACNIC, afrinic(serial="20261101"))[AT_LACNIC + ".md5"]
    with Network(files):
        _, info = bg.load_registry("afrinic", None, TODAY)
    assert info["url"] == AT_APNIC
    files.pop(AT_APNIC)
    with Network(files):
        try:
            bg.load_registry("afrinic", None, TODAY)
        except bg.GlobalBuildError as e:
            assert "checksum file unavailable" in str(e) and "MD5 mismatch" in str(e)
        else:
            raise AssertionError("accepted a copy checked against another copy's MD5")


def test_mirror_older_than_the_published_copy_is_refused():
    published = {"url": PRIMARY, "md5": "ok", "serial": "20261123"}
    files = {PRIMARY: TLS_EOF,
             **served(AT_RIPE, afrinic(serial="20261116", end="20261115")),   # stopped updating
             **served(AT_APNIC, afrinic(serial="20261127", end="20261126"))}
    with Network(files):
        _, info = bg.load_registry("afrinic", published, TODAY)
    assert info["url"] == AT_APNIC and info["serial"] == "20261127"
    assert "older than the copy published last time" in info["failed"][1]
    # The same copy as last week is fine: nothing is lost by publishing it.
    files.update(served(AT_RIPE, afrinic(serial="20261123", end="20261122")))
    with Network(files):
        _, info = bg.load_registry("afrinic", published, TODAY)
    assert info["url"] == AT_RIPE
    # Every copy older -> no publish.
    files.update(served(AT_RIPE, afrinic(serial="20261116")))
    files.update(served(AT_APNIC, afrinic(serial="20261110")))
    with Network(files):
        try:
            bg.load_registry("afrinic", published, TODAY)
        except bg.GlobalBuildError as e:
            assert str(e).startswith("afrinic: no usable copy") and "older" in str(e)
        else:
            raise AssertionError("published registry data older than last week's")


def test_mirror_compared_by_end_date_once_recorded():
    """From this version on meta.json records the end date; it is compared first."""
    published = {"serial": "1795388399", "enddate": "20261123"}
    url = "https://ftp.lacnic.net/pub/stats/ripencc/delegated-ripencc-extended-latest"
    files = {bg.RIRS["ripencc"]: TLS_EOF,
             **served(url, rir("ripencc", ["ripencc|DE|ipv4|5.0.0.0|65536|20100101|allocated|C1"],
                               serial="1795999999", end="20261116"))}
    with Network(files):
        try:
            bg.load_registry("ripencc", published, TODAY)
        except bg.GlobalBuildError as e:
            assert "enddate 20261116 < 20261123" in str(e)
        else:
            raise AssertionError("an older end date was accepted")


def test_without_a_previous_build_a_mirror_must_be_recent():
    files = {PRIMARY: TLS_EOF, **served(AT_RIPE, afrinic(serial="20260920", end="20260919")),
             **served(AT_APNIC, afrinic(serial="20261127", end="20261126"))}
    with Network(files):
        _, info = bg.load_registry("afrinic", None, TODAY)
    assert info["url"] == AT_APNIC and "2026-09-19" in info["failed"][1]
    files.update(served(AT_APNIC, rir("afrinic", ZA, serial="20261127", end="00000000")))
    files.update(served(AT_LACNIC, afrinic(serial="20261101", end="20261031")))
    with Network(files):
        try:
            bg.load_registry("afrinic", None, TODAY)
        except bg.GlobalBuildError as e:
            assert "no end date" in str(e) and "2026-10-31" in str(e)
        else:
            raise AssertionError("used a mirror copy of unknown or old date")


def test_mirror_must_hold_the_registry_asked_for():
    files = {PRIMARY: TLS_EOF, **served(AT_RIPE, afrinic(registry="ripencc")),
             **served(AT_APNIC, afrinic())}
    with Network(files):
        _, info = bg.load_registry("afrinic", None, TODAY)
    assert info["url"] == AT_APNIC and "'ripencc'" in info["failed"][1]


def test_too_small_copy_falls_back():
    files = {**served(PRIMARY, afrinic()), **served(AT_RIPE, rir("afrinic", ZA * 3, end="20261126"))}
    with Network(files):
        bg.MIN_IPV4_RECORDS["afrinic"] = 2
        _, info = bg.load_registry("afrinic", None, TODAY)
    assert info["url"] == AT_RIPE and "only 1 IPv4 records" in info["failed"][0]


def test_every_registry_has_mirrors_elsewhere():
    for name, url in bg.RIRS.items():
        urls = bg.registry_urls(name)
        assert urls[0] == url and len(urls) >= 2, name
        own = url.split("/")[2]
        for m in urls[1:]:
            assert m.startswith("https://") and m.split("/")[2] != own, m
            assert m.endswith(f"/delegated-{name}-extended-latest"), m
        assert len(set(urls)) == len(urls), name
