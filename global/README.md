# IPNova Global Dataset

Every country, IPv4 + IPv6, rebuilt weekly from the delegation files of all five Regional Internet Registries (APNIC, ARIN, RIPE NCC, LACNIC, AFRINIC).

The files themselves are published on the **[`data` branch](https://github.com/harryheros/ipnova/tree/data)**, which is replaced on every build and keeps no history, so the repository stays small. This folder is the entry point.

## Download

| File | Use | Link |
|---|---|---|
| `geoip.dat` | V2Ray `geoip.dat` format, IPv4 + IPv6 | [Download](https://cdn.jsdelivr.net/gh/harryheros/ipnova@data/geoip.dat) |
| `ipnova-global-country.mmdb` | MaxMind DB format, IPv4 + IPv6 | [Download](https://cdn.jsdelivr.net/gh/harryheros/ipnova@data/ipnova-global-country.mmdb) |
| `country/ipv4/<CC>.txt` | IPv4 CIDR list per country | [Browse](https://github.com/harryheros/ipnova/tree/data/country/ipv4) |
| `country/ipv6/<CC>.txt` | IPv6 CIDR list per country | [Browse](https://github.com/harryheros/ipnova/tree/data/country/ipv6) |
| `meta.json` | Build time, sources, per-country counts | [View](https://github.com/harryheros/ipnova/blob/data/meta.json) |
| `SHA256SUMS` | Checksums | [View](https://github.com/harryheros/ipnova/blob/data/SHA256SUMS) |
| `SHA256SUMS.sig` | IPNova's Ed25519 signature of `SHA256SUMS` | [View](https://github.com/harryheros/ipnova/blob/data/SHA256SUMS.sig) |

Direct URLs:

```text
https://cdn.jsdelivr.net/gh/harryheros/ipnova@data/geoip.dat
https://cdn.jsdelivr.net/gh/harryheros/ipnova@data/ipnova-global-country.mmdb
https://cdn.jsdelivr.net/gh/harryheros/ipnova@data/country/ipv4/US.txt
```

Mirror (GitHub raw):

```text
https://raw.githubusercontent.com/harryheros/ipnova/data/geoip.dat
```

## Checking a download

`SHA256SUMS.sig` is IPNova's signature of `SHA256SUMS`, made with the key whose public half is [`keys/ipnova-data.pub`](../keys/ipnova-data.pub). A copy changed on a CDN or mirror fails the first command:

```sh
base64 -d SHA256SUMS.sig > sig.bin
openssl pkeyutl -verify -pubin -inkey ipnova-data.pub -rawin -in SHA256SUMS -sigfile sig.bin
sha256sum -c --ignore-missing SHA256SUMS
```

## Notes

`geoip.dat` contains one entry per country code plus `PRIVATE`, with no service or provider tags.

Country codes mean where an address block is **registered**, not where it is used, for every country: the files hold the registries' data only, plus IPNova's RFC 5737 canaries. IPNova's Asia-Pacific lists are refined with BGP for routing, so for CN / HK / TW / MO / JP / KR / SG they can differ from these files. See the [main README](../README.md#global-dataset) for details.
