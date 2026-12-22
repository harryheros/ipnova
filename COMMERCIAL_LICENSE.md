# Commercial Licensing — IPNova

IPNova is open for non-commercial use under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/).
Commercial use requires a separate written license agreement.

This page explains how the author reads "NonCommercial" (Section 1(i) of
the license) for IPNova, and how to get permission for the uses below. It
does not add terms to CC BY-NC-SA 4.0; where this page and the license text
differ, the license text applies.

---

## What Requires a Commercial License

The following uses require explicit prior written authorization from the author:

- **SaaS deployment** — hosting IPNova as part of a paid or freemium service
- **API resale** — exposing IPNova data or functionality via a commercial API
- **OEM / white-label** — bundling IPNova into a product sold to third parties
- **Enterprise internal use** — deploying IPNova within a commercial organization beyond personal or research use
- **Redistribution** — redistributing IPNova data or outputs as part of a paid product or service
- **Integration into paid products** — embedding IPNova into software or services that generate revenue

---

## What Does Not Require a Commercial License

- Personal, non-commercial use
- Academic research and education
- Open-source projects under a compatible non-commercial license
- Evaluation and testing (non-production)

---

## Which Data a Commercial License Covers

- **The global dataset** (`data` branch: `geoip.dat`, `ipnova-global-country.mmdb`, `country/` lists): built from the five Regional Internet Registries' delegation files only, plus IPNova's own canaries. A commercial license covers it in full.
- **The Asia-Pacific lists** (`output/` on the main branch, 4.4.0 and later): built from APNIC's delegation file and the BGP origins in one RouteViews snapshot, plus IPNova's own rules and canaries. A commercial license covers them in full. RouteViews permits commercial products built on its data with attribution, which IPNova gives and a licensee keeps: "This product utilizes data provided by RouteViews" (https://www.routeviews.org/, CC BY 4.0). Lists published before 4.4.0 were refined with RIPEstat data and are not covered.

---

## Contact

For commercial licensing inquiries, including enterprise plans, OEM rights, API redistribution, and white-label deployment:

→ Use the form at https://novaod.com/licensing  
→ Or write to licensing@novaod.com

Please include a brief description of your intended use case: which data, what it is for, and roughly how widely it will be used.

---

## RuleNova

[RuleNova](https://github.com/harryheros/rulenova)'s rule sets are generated
from IPNova and DomainNova data. Commercial permission for RuleNova is part
of a license for these datasets; ask for it in the same inquiry.

---

## Note on License Upgrades

This project may transition to a stronger commercial license (such as BSL, PolyForm, or a custom proprietary license) in future versions. All versions remain subject to the license terms in effect at the time of their release, as stated in the LICENSE file.
