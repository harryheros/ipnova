"""
bgp.py — which prefixes an AS originates, from RouteViews.

IPNova reads one RIB snapshot of RouteViews' route-views2 collector
(University of Oregon) and keeps, for the ASNs it asks about, the IPv4
prefixes each one originates and how many of the collector's peers carry
each route. Nothing else is taken from the snapshot.

This product utilizes data provided by RouteViews (https://www.routeviews.org/),
used under the Creative Commons Attribution 4.0 International License
(https://creativecommons.org/licenses/by/4.0/).

The snapshot is read with pybgpkit (bgpkit-parser), streamed straight from
the archive; it is imported only when a snapshot is read, so tests and
--bgp-table runs need only the standard library.
"""

import datetime
import ipaddress
import re
from collections import defaultdict

ARCHIVE = "https://archive.routeviews.org/bgpdata"
COLLECTOR = "route-views2"
CREDIT = "Data provided by RouteViews (https://www.routeviews.org/), CC BY 4.0"

# A snapshot from fewer peers, or with fewer routes, is not a view of the
# whole Internet (a collector restarting, a cut-off download) and is refused.
MIN_PEERS = 8
MIN_ROUTES = 5_000_000

_RIB = re.compile(r'href="(rib\.(\d{8})\.(\d{4})\.bz2)"')


def rib_urls(listing, base):
    """The RIB snapshots a RIBS/ directory listing links to, newest first."""
    names = sorted({m.group(1) for m in _RIB.finditer(listing)}, reverse=True)
    return [f"{base}{n}" for n in names]


def latest_ribs(http_get, now=None):
    """The newest snapshots in the archive, newest first: this month's and,
    early in a month, the end of last month's."""
    now = now or datetime.datetime.now(datetime.timezone.utc)
    months = [now.strftime("%Y.%m"),
              (now.replace(day=1) - datetime.timedelta(days=1)).strftime("%Y.%m")]
    out = []
    for ym in months:
        base = f"{ARCHIVE}/{ym}/RIBS/"
        try:
            out += rib_urls(http_get(base, timeout=60), base)
        except Exception:
            continue
        if len(out) >= 3:
            break
    return out


class Table:
    """Prefix -> {origin ASN: peers carrying that route}, for some ASNs."""

    def __init__(self, snapshot, peers, routes, origins):
        self.snapshot = snapshot      # e.g. rib.20261222.1400.bz2
        self.peers = peers            # peers in the whole snapshot
        self.routes = routes          # IPv4 routes in the whole snapshot
        self.origins = {p: dict(d) for p, d in origins.items()}
        by_asn = defaultdict(list)
        for p, d in self.origins.items():
            for asn, n in d.items():
                by_asn[asn].append((ipaddress.ip_network(p), n))
        self._by_asn = {a: sorted(v, key=lambda x: (int(x[0].network_address),
                                                    x[0].prefixlen))
                        for a, v in by_asn.items()}

    @classmethod
    def read_rib(cls, src, asns):
        """Read a snapshot (URL or file) for the given ASNs."""
        import bgpkit  # pybgpkit; only needed here

        asns = {int(a) for a in asns}
        origins = defaultdict(lambda: defaultdict(set))
        peers, routes = set(), 0
        for e in bgpkit.Parser(url=src, filters={"ip_version": "ipv4"}):
            routes += 1
            peers.add(e.peer_asn)
            o = e.origin_asns
            if o and len(o) == 1 and o[0] in asns:   # an AS_SET has no single origin
                origins[e.prefix][o[0]].add(e.peer_asn)
        name = str(src).rsplit("/", 1)[-1]
        return cls(name, len(peers), routes,
                   {p: {a: len(s) for a, s in d.items()} for p, d in origins.items()})

    @classmethod
    def read_tsv(cls, path):
        """Read a table written by write_tsv()."""
        snapshot, peers, routes, origins = "", 0, 0, defaultdict(dict)
        with open(path, encoding="utf-8") as f:
            for line in f:
                line = line.rstrip("\n")
                if line.startswith("#"):
                    for k, v in re.findall(r"(\w+)=(\S+)", line):
                        if k == "snapshot":
                            snapshot = v
                        elif k == "peers":
                            peers = int(v)
                        elif k == "routes":
                            routes = int(v)
                    continue
                if line:
                    p, asn, n = line.split("\t")
                    origins[p][int(asn)] = int(n)
        return cls(snapshot, peers, routes, origins)

    def write_tsv(self, path):
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"# {COLLECTOR} snapshot={self.snapshot} peers={self.peers} "
                    f"routes={self.routes}\n# {CREDIT}\n")
            for p in sorted(self.origins, key=lambda s: ipaddress.ip_network(s)):
                for asn, n in sorted(self.origins[p].items()):
                    f.write(f"{p}\t{asn}\t{n}\n")

    def check(self):
        """Raise when the snapshot is too small to be a full view."""
        if self.peers < MIN_PEERS or self.routes < MIN_ROUTES:
            raise RuntimeError(
                f"RouteViews snapshot {self.snapshot} has {self.peers} peers and "
                f"{self.routes:,} routes (need {MIN_PEERS} and {MIN_ROUTES:,})")

    def prefixes(self, asn, min_peers=1):
        """The prefixes asn originates, carried by at least min_peers peers."""
        return [p for p, n in self._by_asn.get(int(asn), []) if n >= min_peers]

    def origins_of(self, prefix):
        """Every ASN (among those read) seen originating this exact prefix."""
        return set(self.origins.get(str(prefix), {}))

    def summary(self):
        return {"collector": COLLECTOR, "snapshot": self.snapshot,
                "peers": self.peers, "routes": self.routes,
                "credit": CREDIT}
