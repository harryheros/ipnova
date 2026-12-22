# IPNova global dataset (`data` branch)

Generated weekly by https://github.com/harryheros/ipnova — this branch is
force-pushed on every build and keeps no history.

| File | Content |
|---|---|
| `geoip.dat` | V2Ray `geoip.dat` format: every country code, plus `PRIVATE` |
| `ipnova-global-country.mmdb` | MaxMind DB format, IPv4 + IPv6, `database_type` = `GeoLite2-Country` |
| `country/ipv4/<CC>.txt`, `country/ipv6/<CC>.txt` | Plain CIDR lists |
| `meta.json` | Sources, per-country counts, build info |
| `SHA256SUMS` | Checksums of every file |
| `SHA256SUMS.sig` | IPNova's Ed25519 signature of `SHA256SUMS`, base64 |

Source: the delegation files of APNIC, ARIN, RIPE NCC, LACNIC and AFRINIC,
and nothing else, for every country. When a registry's own server fails,
its file comes from another registry's mirror of it; `meta.json` then names
the copy used (`url`, `mirror_of`). The data shows where an address block is
**registered**, not where it is used. Country codes are the registries' own
(ISO 3166 alpha-2, plus registry codes such as `EU` and `AP`). The seven
Asia-Pacific lists on the main branch are refined with BGP for routing and
can differ from these files.

To check a download, verify the signature with IPNova's public key
(`keys/ipnova-data.pub` on the main branch), then the checksums:

    base64 -d SHA256SUMS.sig > sig.bin
    openssl pkeyutl -verify -pubin -inkey ipnova-data.pub -rawin -in SHA256SUMS -sigfile sig.bin
    sha256sum -c --ignore-missing SHA256SUMS

Licence: CC BY-NC-SA 4.0 — see the main branch.
