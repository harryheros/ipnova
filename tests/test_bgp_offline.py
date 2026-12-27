#!/usr/bin/env python3
"""The Asia-Pacific lists from registry data and RouteViews only (4.4.0).

APNIC's delegation file says where address space is registered; one
RouteViews snapshot says which AS originates which prefix. The cloud
companies register blocks in Singapore and run some of them in mainland
China: a block registered in SG that a mainland China cloud AS originates
is listed in CN. Nothing else moves, so international cloud space stays
where it is registered. All tests are offline.
"""

import contextlib
import datetime
import ipaddress
import json
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
for _p in (str(ROOT), str(ROOT / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import bgp  # noqa: E402
import generate_ip_list as g  # noqa: E402

net = ipaddress.ip_network

APNIC = "\n".join([
    "2|apnic|20261222|9|19830613|20261221|+1000",
    "apnic|CN|asn|37963|1|20070101|allocated",
    "apnic|CN|asn|45090|1|20070101|allocated",
    "apnic|CN|asn|38365|1|20070101|allocated",
    "apnic|CN|asn|58593|1|20120504|allocated",
    "apnic|CN|asn|45102|1|20090101|allocated",     # Alibaba US: international
    "apnic|CN|asn|132203|1|20120313|allocated",    # Tencent Cloud Intl: international
    "apnic|SG|ipv4|8.128.0.0|4194304|20200101|allocated",   # 8.128.0.0/10
    "apnic|HK|ipv4|47.56.0.0|131072|20200101|allocated",    # 47.56.0.0/15
    "apnic|JP|ipv4|126.0.0.0|16777216|20200101|allocated",
    "apnic|CN|ipv4|1.0.1.0|256|20200101|allocated",
    "apnic|HK|ipv4|1.0.2.0|256|20200101|allocated",
]) + "\n"

TABLE = """\
# route-views2 snapshot=rib.20261222.1400.bz2 peers=20 routes=18738866
8.130.0.0/16\t37963\t17
8.140.0.0/16\t37963\t17
8.140.0.0/16\t45102\t9
8.150.0.0/16\t37963\t1
8.160.0.0/16\t45102\t17
47.56.0.0/16\t37963\t17
101.200.0.0/16\t37963\t17
170.106.0.0/16\t132203\t17
126.1.0.0/16\t13335\t1
""" + "".join(  # every anycast network originates something in a full snapshot
    f"5.{i}.0.0/16\t{asn}\t20\n" for i, asn in enumerate(sorted(g.EXCLUDED_ASNS)))


@contextlib.contextmanager
def patched(**attrs):
    saved = {k: getattr(g, k) for k in attrs}
    try:
        for k, v in attrs.items():
            setattr(g, k, v)
        yield
    finally:
        for k, v in saved.items():
            setattr(g, k, v)


def holds(cidrs, cidr):
    n = net(cidr)
    return any(n.subnet_of(net(c)) for c in cidrs)


def run_build(apnic=APNIC, table=TABLE, *extra):
    """main() on the fixtures; returns ({cc: [cidr]}, meta, data)."""
    with tempfile.TemporaryDirectory() as out:
        tsv = Path(out) / "bgp.tsv"
        tsv.write_text(table)
        o = Path(out) / "o"
        with patched(download_apnic_data=lambda: apnic):
            g.main(["-o", str(o), "--skip-canary", "--skip-sanity",
                    "--bgp-table", str(tsv), *extra])
        meta = json.loads((o / "meta.json").read_text())
        data = json.loads((o / "data.json").read_text())
    lists = {cc: data["regions"][cc]["cidrs"] for cc in g.TARGET_REGIONS}
    return lists, meta, data


def test_snapshot_that_is_not_a_full_view_falls_back():
    full = g.bgp.Table("full", g.bgp.MIN_PEERS, g.bgp.MIN_ROUTES, {})
    short = g.bgp.Table("short", g.bgp.MIN_PEERS, g.bgp.MIN_ROUTES - 1, {})
    saved = g.bgp.latest_ribs, g.bgp.Table.read_rib
    try:
        for tables, want in (([short, full], "full"), ([full, short], "full"), ([short, short, full], None)):
            by_url = {f"https://x/{i}": t for i, t in enumerate(tables)}
            g.bgp.latest_ribs = lambda http_get, by_url=by_url: list(by_url)
            g.bgp.Table.read_rib = staticmethod(lambda url, asns, by_url=by_url: by_url[url])
            try:
                got = g.load_bgp_table().snapshot
            except RuntimeError as e:
                assert want is None and "4,999,999 routes" in str(e)
            else:
                assert got == want
    finally:
        g.bgp.latest_ribs, g.bgp.Table.read_rib = saved


def test_sg_registered_space_a_mainland_cloud_as_originates_is_listed_in_cn():
    lists, meta, data = run_build()
    assert holds(lists["CN"], "8.130.0.0/16")
    assert not holds(lists["SG"], "8.130.0.0/16")
    obj = next(o for o in data["regions"]["CN"]["cidr_objects"] if o["cidr"] == "8.130.0.0/16")
    assert (obj["source"], obj["asn"], obj["level"]) == ("bgp", 37963, "L1")
    rel = meta["parsing"]["cloud_relocation"]
    assert rel["moved_addresses"] == {"SG->CN": 65536}
    assert rel["asns"]["37963"]["source"] == "routeviews"


def test_international_cloud_space_stays_where_it_is_registered():
    lists, _meta, _data = run_build()
    assert holds(lists["SG"], "8.160.0.0/16")        # Alibaba US
    assert not any(holds(lists[cc], "170.106.0.0/16") for cc in lists)  # Tencent Intl, unregistered here


def test_doubtful_routes_move_nothing():
    lists, _meta, _data = run_build()
    # also originated by an international AS
    assert holds(lists["SG"], "8.140.0.0/16") and not holds(lists["CN"], "8.140.0.0/16")
    # seen by a single peer
    assert holds(lists["SG"], "8.150.0.0/16") and not holds(lists["CN"], "8.150.0.0/16")


def test_space_registered_outside_sg_never_moves():
    lists, meta, _data = run_build()
    assert holds(lists["HK"], "47.56.0.0/15")
    assert not holds(lists["CN"], "47.56.0.0/16")
    assert meta["parsing"]["cloud_relocation"]["left_in_place"] == {"HK": 65536}


def test_mainland_cloud_space_outside_the_regions_joins_cn():
    lists, meta, _data = run_build()
    assert holds(lists["CN"], "101.200.0.0/16")
    sup = meta["parsing"]["cloud_supplement"]
    assert sup["kept_per_region"] == {"CN": 1}
    assert sup["dropped_no_location"] == 1


def test_a_mainland_asn_must_be_registered_in_cn():
    apnic = APNIC.replace("apnic|CN|asn|37963|", "apnic|SG|asn|37963|")
    lists, meta, _data = run_build(apnic)
    assert holds(lists["SG"], "8.130.0.0/16") and not holds(lists["CN"], "8.130.0.0/16")
    assert 37963 in meta["parsing"]["cloud_relocation"]["not_registered_in_cn"]


def test_anycast_networks_are_excluded_from_their_routes():
    lists, meta, _data = run_build()
    assert holds(lists["JP"], "126.0.0.0/16") and not holds(lists["JP"], "126.1.0.0/16")
    assert meta["exclusion"]["mode"] == "routeviews+static"


def test_skip_bgp_keeps_registrations_and_the_static_list():
    lists, meta, _data = run_build(APNIC, TABLE, "--skip-bgp")
    assert holds(lists["SG"], "8.130.0.0/16") and holds(lists["JP"], "126.1.0.0/16")
    assert meta["build"]["bgp"] is None
    assert meta["exclusion"]["mode"] == "static_only"


def test_meta_names_routeviews_and_nothing_of_ripestat():
    _lists, meta, _data = run_build()
    b = meta["build"]["bgp"]
    assert (b["collector"], b["snapshot"], b["peers"]) == ("route-views2", "rib.20261222.1400.bz2", 20)
    assert "RouteViews" in b["credit"] and "RouteViews" in meta["source"]
    text = json.dumps(meta).lower()
    assert "ripestat" not in text and "stat.ripe" not in text and '"ripe"' not in text
    src = Path(g.__file__).read_text()
    assert "stat.ripe.net" not in src and "geoloc" not in src.lower()


def test_a_small_snapshot_is_refused():
    small = TABLE.replace("peers=20 routes=18738866", "peers=3 routes=120000")
    with pytest.raises(RuntimeError, match="peers"):
        run_build(APNIC, small)


def test_table_round_trip_and_peer_floor():
    t = bgp.Table("rib.x.bz2", 20, 18_000_000,
                  {"8.130.0.0/16": {37963: 17}, "8.150.0.0/16": {37963: 1}})
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "t.tsv"
        t.write_tsv(p)
        assert "RouteViews" in p.read_text()
        u = bgp.Table.read_tsv(p)
    assert (u.snapshot, u.peers, u.routes) == ("rib.x.bz2", 20, 18_000_000)
    assert u.prefixes(37963) == [net("8.130.0.0/16"), net("8.150.0.0/16")]
    assert u.prefixes(37963, min_peers=2) == [net("8.130.0.0/16")]
    assert u.origins_of("8.150.0.0/16") == {37963}


def test_latest_snapshots_newest_first_and_last_month_early_on():
    listing = ('<a href="rib.20261201.0000.bz2">x</a><a href="rib.20261201.0200.bz2">x</a>')
    last = '<a href="rib.20261130.2200.bz2">x</a><a href="rib.20261130.2000.bz2">x</a>'

    def get(url, timeout=60):
        if "/2026.12/" in url:
            return listing
        if "/2026.11/" in url:
            return last
        raise OSError(url)

    urls = bgp.latest_ribs(get, now=datetime.datetime(2026, 12, 1, 3, tzinfo=datetime.timezone.utc))
    assert [u.rsplit("/", 1)[1] for u in urls] == [
        "rib.20261201.0200.bz2", "rib.20261201.0000.bz2",
        "rib.20261130.2200.bz2", "rib.20261130.2000.bz2"]
    assert urls[0].startswith(bgp.ARCHIVE + "/2026.12/RIBS/")
