# Undertow

Undertow is a register of the covert influence operations that Meta, Google, OpenAI, Anthropic, TikTok and the EU's
diplomatic service (EEAS) have publicly disrupted or named.

**Live site: <https://undertow.theintelligence.company>**

[![A chart of disclosed influence operations since January 2024, one row per publisher](site_src/og-card.png)](https://undertow.theintelligence.company)

Each entry records who disclosed the operation and when, which country the publisher ties it to, whom it targeted, and
which DISARM v1.6.1 techniques the publisher's words describe. The whole register is published as a
[GeoJSON feed](https://undertow.theintelligence.company/data/feed.geojson) and a
[STIX 2.1 bundle](https://undertow.theintelligence.company/data/stix.json).

- **Origin is the country the publisher ties an operation to.** Some publishers say where the operators worked, and
  Google says only "linked to". Origin is never read as who directed the operation.
- **Two other kinds of entry are kept apart:** reports by independent researchers (DFRLab, CheckFirst, CORRECTIV) and
  the G7 Rapid Response Mechanism, and organisations under US or EU sanctions for this activity.
- **Nothing identifies a person or an account.** No indicator values, account handles, URLs, domains or names of
  individuals are kept.
- **Counts show what publishers chose to disclose,** not how much influence activity there is.

## Method

[`doctrine/method.md`](doctrine/method.md) says how each source is read,
[`doctrine/confidence-mapping.md`](doctrine/confidence-mapping.md) how confidence is set, and
[`doctrine/sources.json`](doctrine/sources.json) lists every source with its terms and grade.

## How the register is checked

Four checks run before each deploy. If one of them fails, the deploy stops and the last good version of the site stays up.

- The automated tests run on recorded replies from the publishers.
- The shared doctrine files in `doctrine/kit/` are compared with their list of checksums, so an edited copy is found.
- The registers in `config/register/` and `doctrine/`, every item of the feed and the STIX bundle are checked against
  their formats.
- The published data files are scanned for account handles, defanged links and any web address outside a fixed list of
  publishers' and reference pages.

The rows for Anthropic and the EEAS were entered by machine from the reports and then read a second time by machine.
The rules that tag DISARM techniques have no accuracy figure yet. The page's
[Method section](https://undertow.theintelligence.company/#method) says how many items of the feed an analyst has read
against their source.

## Run it

Python 3.12 or later, standard library only.

```bash
python tools/undertow.py collect && python tools/undertow.py build && python tools/undertow.py check
python -m unittest discover -s tests
```

The link-preview image is drawn by hand with `tools/make_card.py`, which needs Pillow.

## Licence

Copyright © 2026 Thomas Brummer, The Intelligence Company. Undertow's code is licensed under the GNU Affero General Public License
v3.0 (`LICENSE`). Third-party and shared files keep their own licences, and data keeps its sources'
terms; both are listed in `NOTICE`.

## AI assistance

The Intelligence Company builds and maintains this repository with AI coding agents (Anthropic's Claude Code).
Automated tests run on each pull request.
