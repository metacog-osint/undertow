# Undertow method (`undertow-1.1`)

## Purpose
Undertow records influence operations that platforms and governments have publicly disrupted or named: who
published the takedown, when, which country the publisher ties the operation to, whom it targeted, at what scale, and
which DISARM techniques the publisher's own description shows. It is the suite's influence-operations layer.
**Operation level only.** It never stores indicator values, account handles, URLs or domains, or the names of
individuals. It states no probability.

## Lanes (first live slice, 14 Nov 2026)

| Lane | Source | Read how | Cadence | Kept |
|---|---|---|---|---|
| `meta` | Meta threat-research repository on GitHub (MIT) | README table and each network's Markdown file; one GitHub API call for the dates files were added | Twice a year | Title, period, origin, targets, the organisations Meta names, Meta's counts with the followers of each audience, Meta's network summary (scrubbed, quoted under MIT), the indicator **count** by type |
| `google` | Google Influence Operations Bulletin | Quarterly pages found from blog.google's security RSS and the URL pattern, Q1 2026 onward | Quarterly | Month, counts of channels, blogs, accounts and domains, the linked-to country, languages, countries named in the stance, the page's publication date. No bulletin text. Unparsed entries kept and counted |
| `openai` | OpenAI news RSS feed only | `openai.com/news/rss.xml`; report pages never fetched (OpenAI's terms bar programmatic extraction) | Irregular | Operation name, origin wording, the one-line summary (scrubbed, quoted with credit) |
| `anthropic` | Anthropic's threat reports and posts (from 28 Dec 2026) | Entered once into `config/register/anthropic.json`, each row cited to its report and PDF page. No run fetches anthropic.com: the Consumer Terms bar crawling the Services and do not say whether the site is one of them | Occasional; a new report is entered by hand | The case name Anthropic gives (GTG numbers), attribution wording, operators it names, targets, counts, its Breakout Scale category, short behaviour quotes with pages |
| `tiktok` | TikTok's reports to the EU Code of Conduct on Disinformation | Transparency Centre JSON, `disinfocode.eu/reports/tiktok/<n>/json`; never tiktok.com (TikTok's terms bar automated extraction) | Semiannual | Origin, target audience, accounts, followers, the month where the elections chapter gives it, TikTok's description (scrubbed). An origin or a figure TikTok leaves out stays missing |
| `eeas` | EEAS 4th report on FIMI threats (March 2026) | Named Information Manipulation Sets entered once into `config/register/eeas-fimi-4.json`, each row cited to its printed page; the FIMI page is read each run for a newer report | Annual | Name, aliases EEAS gives, attribution wording, operators EEAS names, alignment, targets, counts, short behaviour quotes with pages |
| `dfrlab` | Atlantic Council's Digital Forensic Research Lab (from 16 Nov 2026) | `dfrlab.org/feed/` RSS pages, one at a time with a pause; never the article pages | Several a month | Reporter lane (below). Grade B2 |
| `checkfirst` | CheckFirst, a Finnish research firm (from 16 Nov 2026) | `checkfirst.network/feed/` RSS pages, as DFRLab's | A few a month | Reporter lane. Grade B2 |
| `correctiv` | CORRECTIV, a German investigative newsroom, English feed (from 16 Nov 2026) | `correctiv.org/en/feed/` RSS pages, as DFRLab's | Several a week, few on influence operations | Reporter lane. Grade B3: a newsroom often reports other researchers' findings |
| `ofac` | US Treasury, Office of Foreign Assets Control: the SDN list (from 29 Nov 2026) | `SDN.CSV`, `ALT.CSV`, `ADD.CSV` and `SDN_ADVANCED.ZIP` from OFAC's Sanctions List Service, read whole each run | Changes several times a month | Sanctions lane (below). Grade A1 |
| `eusanctions` | The EU's consolidated list of persons, groups and entities subject to financial sanctions (from 29 Nov 2026) | Financial Sanctions Files XML v1.1 (public download token), read whole each run | Changes several times a month | Sanctions lane (below). Grade A1 |
| `watch` | Undertow's watch register, `config/register/watch.json` (from 16 Nov 2026) | Entered by hand from the private triage list (below) | When a row is promoted by hand | Reported activity entered by hand after review: activity a reporter lane does not match by title (unnamed, or naming tracked operations only in the report's text) |

**What is taken from Meta's files.** Meta gives one number of followers per audience: the accounts that followed the
Pages, the Groups or the Instagram accounts. Undertow keeps each number and never adds them up, because the same people
can be in more than one audience. Where a file gives figures for several campaigns, each campaign keeps its own. The
organisations come from `config/register/meta-organisations.json`, which quotes Meta's words for each one. An operator
is an organisation that Meta attributes the network to, or that Meta says ran a campaign in the file. An organisation
that Meta ties to the network in weaker words is a linked organisation. An organisation is left out where Meta ties only
some of the people behind a network to it. Targets come from the Targets column of the README. Where the text of a file
states target countries that the column leaves out, a row in `config/register/targets.json` adds them and quotes the
sentences. A country that the text only mentions is not a target.

**Google's dates.** An entry's date is the day its bulletin was published, which the page's metadata gives. The page
also prints a "last updated" date. That date is kept with the disclosure and is not used as the entry's date, because
on the Q1 and Q2 2026 bulletins it is the last day of the quarter, more than four weeks before publication. Google
published its 2024 bulletins inside the quarter and added entries later, so an entry of a later month than the
publication takes the day the page last changed.

**OpenAI's dates.** OpenAI's feed dates the case studies of a report at midnight on the first of a month. Undertow reads
that as the month alone. The item's `data_as_of_precision` is `month`, the page and the disclosure's title print the
month, and the source entry gives no `published_at`, because a source has no field that says how exact its date is.

**What is taken from Anthropic's reports.** Only the operations that Anthropic itself describes as influence
operations, or as deceptive political news or account networks, are included; its cases of fraud, malware,
surveillance, weapons and other misuse are left out, and the register lists them with the reason.

**Reporter lanes** keep an article only when its title or one-line description names an operation already listed in
`config/operations.json` (by name or a publisher-given alias, case-sensitive). They keep the operations named, the
date, the link, countries named and platforms from a fixed list. They never keep the reporter's title, text, authors
or attribution, because headlines name individuals. A match on a name says that the reporter wrote about the
operation, not that it found the operation running.

**The sanctions lane** keeps one item per designated **organisation**, read from the official list itself. It keeps
every organisation listed under a programme that `config/sanctions.json` names because the programme is about
election interference or information manipulation (for OFAC, E.O. 13848, tag `ELECTION-EO13848`; for the EU, the
regime on Russia's destabilising activities, code `RUSDA`, Decision (CFSP) 2024/2643, which also covers sabotage and
other hybrid activity), and any organisation, on any programme, whose
printed name or alias is one `config/sanctions.json` gives for an organisation a publisher names as running a tracked
operation, at the country and under a programme that table gives (Social Design Agency, ANO Dialog and Struktura are
listed under `RUSSIA-EO14024`, not E.O. 13848, and by the EU under `UKR`). It keeps the list's entry number, printed
name, programmes, address countries, the day the entry was first listed and, from OFAC's file, its legal bases. It
links the publisher's notice for that day: OFAC's Recent Actions page, or the EU's Official Journal act of that day
(the list's own page when the entry names no act of that day).

**A list does not date each programme.** It gives one day for an entry, the day it was first listed, and a programme
can be added later. E.O. 13848 was signed on 12 September 2018, and its tag is on organisations first listed in
October 2007 and March 2018. So an item says "designated under" a programme, with the day, only where that day can
belong to that programme and nothing else on the entry can explain it. The day must not be before the act behind the
programme, and no other legal basis on the entry (for the EU, no other programme) may have been in force on that day.
Every other item says when the organisation was first listed, which programmes the list gives for it now, and that the
list does not say when each was added. The item's date and its `event_start` are always the day of the first listing.

A person on the list is never kept. An item that is dated under its programme says how many individuals were designated
the same day under the same programme, and it says nothing else about them. They are counted by the same rule, and the
number reads "at least" where more people first listed that day are under the programme now. An entry whose printed name reads as a
person's own business ("IP ...") is counted as withheld. Birth dates, identity documents, addresses and remarks are
never kept. A designation is the government's legal act, not a disclosure of an operation: it names no
operation, adds no origin and changes no confidence. An organisation matched to one keeps that link apart
(`operations_via_org`), so it never counts as a publisher naming the operation. Graded A1: the list is the act.

## What an item is
Two units, kept apart (16 Nov 2026). Both are kind `observation`, tier `routine`, `status_class: reported`.

- **A disclosure:** one item per network or operation a platform or government disclosed. Source grade **A2**: the
  publisher is reliable on its own enforcement actions; the takedown is probably true and cannot be confirmed from
  outside. Disclosures arrive 1 to 8 months after the activity.
- **Reported activity:** one item per operation and reporter. It says that an independent reporter has reported the
  operation while it runs: the reporter, the first and last report, the number of reports and their links, and a
  state. The state is **active** while the last report is no more than 180 days old, and **quiet** after that.
  It is never "ended": a reporter falling silent is not evidence that an operation stopped. 180 days, because
  DFRLab's 15 reports on tracked operations span 30 months. Graded by the reporter, B2 or B3.

**Two ways in.**
1. Tracked operations are matched automatically by the reporter lanes.
2. New, unnamed activity goes to a **private triage list**. `python tools/undertow.py triage` runs on the analyst's laptop
   only (it refuses to run in GitHub Actions). It reads each reporter's feed back 60 days and writes
   influence-worded articles that name no tracked operation to `data/triage.jsonl`, which is git-ignored and never
   published. `check` fails if any of its headlines reaches a published file. What matters is promoted by hand into
   the **watch register**: a cited row with the operation as the reporter frames it (never a person's name), the
   countries, the first report and the reporter's attribution wording. A row can later be closed into a disclosure
   when a platform names the network.

**Origin from a reporter.** A reporter lane never adds an origin. A watch row's origin counts toward our origin
confidence only when the analyst has checked the row and the reporter shows its own evidence for the origin
(`origin_evidence: own`). A reporter repeating a platform's or government's attribution (`cites-other`) is the same
line counted twice, so it does not count. The cap stays Moderate.

**Baseline (16 Nov 2026).** No anomaly rule and no warning tier before 10 watch rows are closed into a
takedown. The baseline is the watch register, not name matches:
- `UT-IND-3`: days from a watch row's first report to the takedown it is closed into (`closed_into`).
- `UT-IND-4`: the share of watch rows a takedown closes within 12 months.
Both are described (median, range, share) and never fire a rule.

Name-matched lead time was measured on 16 Nov 2026 and set aside. Over
34.5 months, 2 of 22 named takedown events had a reporter's report before them, both Doppelganger and
left-censored, because platforms coin most operation names in the disclosure itself. Such pairs are shown as facts,
never rated.

**Unusual enforcement (Dismantled baseline).** Each platform's takedowns are counted per period at its own grain
(Google per quarterly bulletin, Meta and TikTok per report, OpenAI per calendar quarter of its posts,
Anthropic per report or post) against that publisher's own previous 8 periods, publishers kept apart. A period with 8 earlier periods whose count is above
their maximum or below their minimum is marked outside its record and gets one `UT-ENFORCEMENT-*` item. That item is
tier anomaly ("unusual enforcement against the publisher's own record", never a reading of activity) only while the
rule marks no more than 5% of that publisher's rated periods, the feed contract's cap for a series
(`baseline_ref.flag_rate`); otherwise it is routine and says so. A range rule over 8 earlier periods marks about 2
periods in 9 when nothing has changed, so at least 20 rated periods are needed before one mark can stay within 5%.
A period still being filled is never marked below its range: a Google bulletin until its quarter has ended and the
page's metadata gives a publication or change on or after the quarter's last day, an OpenAI quarter until it has
ended, a Meta or TikTok report until a later report exists. A count only grows, so "above" is marked on an open
period too. The half-year technique mix counts an item in the half-year of its disclosure date.

**Google's two series.** Google's record joins two bulletins. The periods up to Q4 2025 come from the older TAG Bulletin
of its Threat Analysis Group, and those from Q1 2026 on come from its Influence Operations Bulletin. The seven bulletins
of 2025 and 2026 were compared on 30 Dec 2026. An entry means the same in both series. The introduction and the form of
the sentence are the same, and the median entry with YouTube channels has 20 to 40 of them in the bulletins of 2025 and
28 to 37 in those of 2026. What changed is how often Google names the country that a campaign is linked to. That country
is missing from 4 of the 179 entries of 2025, and from 9 of 91, 78 of 158 and 18 of 93 entries in the first three
bulletins of 2026. Many of these entries name a country in another role, such as the one whose government the content
supported. Each Google period therefore also carries the number of its entries that name the linked country (`named`),
the range of that number over the previous 8 periods (`named_trailing`) and whether the period would be outside it
(`named_outside`). On that count Q1 2026 is still above its record (82 against 27 to 55). Q2 2026 is inside it (80
against 28 to 82), so its mark "above" rests on the entries that name no linked country. The rule and its marks use every
entry, as they do for the other publishers.

**One campaign can have several Google entries.** A Google entry is one takedown in one month, and the bulletins do not
say which entries concern the same campaign. Some cases come back month after month. In each of the first nine months of
2025, for example, one entry belongs to an investigation linked to China that Google calls ongoing, and Google adds that
its findings are consistent with its earlier reports. In the first three quarters, 37 of the 127 entries of 2025 and 66 of
the 342 entries of 2026 repeat the description and the linked country, if any, of an entry from an earlier month of that
year, when case and punctuation are ignored. With each pair of country and description counted once, the numbers are 86
and 265, so repeated entries do not explain the rise. These numbers were counted on 30 Dec 2026.

**The finding at the top of the page.** The page opens with a comparison that the build computes from these counts
(`finding` in `data/snapshot.json`). It sets the takedowns that Google listed for the closed quarters of the newest year
against those of the same quarters a year earlier, and does the same for the takedowns linked to Russia. The next
sentences state the limit. Google chose what to list, one campaign can have several takedowns, and some takedowns are not
linked to a country. The page shows no finding while one of these quarters is missing.

`python tools/undertow.py closing` (laptop only) lists, for each open watch row, the disclosures from its first
report up to 12 months later that share a country with it or name its tracked operation. It shows each one's
period, because a quarterly bulletin published after the report may cover action taken before it. A candidate is a
lead for the analyst to read, never a finding, and a row is closed by hand. Part of any lead time is the referral pipeline:
platforms often act because researchers send them what they found, so lead time is not an independent warning
signal.

## Three questions kept apart
1. **Did the takedown happen?** The publisher's own report of its own action: A2, `reported`.
2. **Which country does the publisher tie it to?** (origin) The publisher's judgment, kept verbatim
   (`origin_wording`) with the publisher's stated level (`origin_level_stated`: high, moderate, none or none stated;
   see `confidence-mapping.md`). Some publishers say where the operators worked. Google says only that a campaign is
   "linked to" a country: that is recorded as its origin, never as a location, and in STIX as `related-to`. The only
   exceptions so far are two entries of the Q4 2024 bulletin, which say "originating from". The lane reads those words
   as a stated origin, with the level moderate and the STIX relationship `originates-from`.
3. **Who directed it?** Recorded only when a publisher names an operator (`sponsor`, as reported actors).
   An organisation the publisher ties to an operation in weaker words ("linked to", "leveraged by") is kept apart
   as `linked_orgs`, with the publisher's words: an actor whose part is not established (role `unknown`), a STIX
   identity with `related-to`, never an operator, and with a country only where the publisher gives one.
   **Origin is never read as sponsorship.** "Aligned with Russia" (EEAS on Storm-1516 and Operation Overload, which
   it calls non-attributed) is recorded as alignment, never as origin.

Our confidence follows tic-confidence-1.0 and is about question 2 only: see `confidence-mapping.md`.

## Text guards (`undertow/text.py`)
Every sentence kept from a publisher passes `scrub()`: URLs, e-mail addresses, @handles, defanged values and bare
domains become "[link withheld]"; a run of two or more capitalised words that are not known places,
organisations, platforms, operation names or ordinary words, or one after a title ("Prime Minister X"), becomes
"[name withheld]". The rule leans towards withholding. A single surname with no title before it is not caught; that
is assumption UT-ASM-4, marked strained. The count of withheld spans is on every item. The build's `check` scans
every published file for defanged values, handles and URLs outside the publishers' own disclosure pages.

## DISARM (`config/disarm_rules.json`)
DISARM Framework v1.6.1 (CC BY-SA 4.0). A technique is attached only when a rule in the published table matches the
publisher's own words; the matched phrase is kept (for Google, not kept: facts only). `basis: mapped` means it is
Undertow's reading, not the publisher's claim; `basis: reported` is for a publisher that cites an id for one
operation (none in this slice). A behaviour no rule matches stays as text. **An analyst reviewed the rule table on 15
Nov 2026 (UTC).** The review kept 15 rules as drafted. It narrowed the other two, so that an unnamed medium is not read
as images and a standalone website is not read as a news site. All 17 rules were accepted on 19 Nov 2026, and every item
says that the table is reviewed (`disarm_rules_status`). A narrower rule for AI-generated text (dr-02) was accepted on 30
Dec 2026. An unnamed medium, as in "AI-generated content", is no longer read as text either.

## Outputs
- `data/feed.geojson`: tic-feed/2. Geometry only on stated target countries (16 Nov 2026), never on a country a
  description merely names, because those often include where the operators are said to be. Google and OpenAI name
  no target, so their items have no geometry; the countries their stance or summary names stay in `countries` and
  `countries_named` and in the summary. A reporter's item is marked only at countries its reports name that a
  platform's or the EEAS's disclosure of the same operation records as targets (`activity.place`); a watch row at
  the countries entered as its targets.
- `data/stix.json`: a STIX 2.1 bundle with deterministic UUIDv5 ids. Report per disclosure, campaign per network,
  a report per reported-activity item on the operation's intrusion-set (no campaign, origin or relationship),
  location with `originates-from` (for Google's "linked to", `related-to`) and `targets`, DISARM's own attack-pattern objects (unchanged, with DISARM's CC
  BY-SA marking) with `uses`, intrusion-set with `attributed-to` for named operations, TLP:CLEAR and a statement
  marking per source licence. Never: indicator, observed-data, cyber-observables, an identity for a person.
- `data/events.json`: expected next disclosures for Verdict's calendar, on each publisher's past pattern. Dates
  only, no probabilities; none is a published schedule. Google's next bulletin takes the middle of the days its
  predecessors were published after their quarter ended, and the title gives the earliest and latest. Only the
  bulletins since the start of 2025 count, because the four of 2024 were published inside their quarter.

## What the method does not do
- It does not judge whether an operation worked, how far it reached, or who sponsored it. Anthropic's Breakout Scale
  category is kept as Anthropic's own rating (`breakout_category`).
- It does not read OpenAI's report pages or tiktok.com, so OpenAI's Breakout Scale and TikTok's monthly list are
  missing.
- TikTok's Code of Conduct reports cover only networks that touched Europe or a crisis, 3 to 8 months behind TikTok's
  own monthly list.
- Google names no target; the countries its stance names are not targets.
- Anthropic's reports give no activity period in a common form, so its items take the report's date.
- An AI company sees an operation while its content is being made, and a platform sees it after it is posted. Counts
  from the two are not comparable.

## Versions
- **`undertow-1.1` (30 Dec 2026).** Origin is defined as the country the publisher ties an operation to. Until then the
  text said that every origin was where the operators were, which Google's "linked to" does not say. Google's entries
  read "none stated" for the publisher's level, where they had read "moderate", and their STIX relationship to the
  country is `related-to`, where it had been `originates-from`. The same version corrects published facts:
  - **Sanctions.** An item no longer says that an organisation was designated under a programme on the day it was first
    listed when the list does not show that. This changes 28 of the 44 OFAC items, three of which had named a day
    before E.O. 13848 existed. Two EU items (Struktura and ANO Dialog) now carry the day they were listed, 28 July
    2023, where they had the date of the last act that amended the entry, 13 September 2024.
  - **TikTok.** Eight networks in the elections chapter of the September 2025 report are included for the first time:
    three operated from Germany, two from Poland, two from Romania, and one that targeted a Portuguese audience, for
    which TikTok gives no size or origin.
  - **Google's dates.** An entry carries the day its bulletin was published, from the page's metadata. The 249 entries
    of the Q1 and Q2 2026 bulletins had carried the "last updated" date the page prints, 31 March and 30 June, and now
    carry 8 May and 31 July. The technique mix counts 91 Google items in the first half of 2026 and 251 in the second.
  - **OpenAI's May 2024 report.** The report of 30 May 2024 covers several operations and is now a round-up, like
    OpenAI's later reports. It had been counted as a network (UT-OPENAI-91e61ea05c) beside the four case studies taken
    from it. The item leaves the feed, which says nothing about any operation.
  - **Expected bulletin date.** The expected date of Google's next bulletin follows from the publication dates held
    here. The seven bulletins since the start of 2025 were published 21 to 45 days after their quarter ended. The text
    had said 0 to 31 days.
  - **Google's Q4 2024 count.** The counts register now holds the 38 entries of the Q4 2024 bulletin, where it had held
    36. Two were missing because they say "originating from" (Bangladesh and Ukraine), a wording the program did not
    read. Google's mean over the previous 8 periods rises by 0.2 to 0.5, and no period changes its mark.
  - **Google's two series.** The baseline, the page and the two enforcement items now say that Google's periods before
    Q1 2026 come from its older TAG Bulletin. They had compared the periods without saying that they come from two
    bulletins. Each Google period also counts the entries that name a linked country. No mark changes. The titles of the
    105 entries without one now say "no linked country named". They had said "no country named", although at least 86 of
    the 105 name a country in another role.
  - **The finding at the top of the page.** The page now opens with the comparison described above and its limit. It had
    opened with the number of reported activities. For its first hours on 30 Dec 2026 the finding said "campaigns", which
    a reader could take for 342 different campaigns. It now says "takedowns", because one campaign can have several.
  - **What an analyst has read.** The page's Method section now gives the number of feed items that an analyst has read
    against their source, out of all items (`review` in `data/snapshot.json`). It is 0 of 537 on 30 Dec 2026.
  - **The dates of the rule review.** This document had dated the review of the DISARM rule table to 14 Nov 2026, its
    date in US Central time. It now gives the date in the rule table, 15 Nov 2026 in UTC, and the date of acceptance.
  - **The rule for AI-generated text.** Rule dr-02 had read "AI-generated content" as text (T0085.001), although those words
    do not name the medium. It now needs a noun that names text: an article, a post, a comment, text or written content. The
    words before that noun stop at a preposition or a relative pronoun, and "AI" has to start a word, so the end of "OpenAI"
    no longer counts. Of the 24 items with the technique, 11 lose it, and nine of those have no technique left. The number
    of items with a technique falls from 65 to 56. Three items show a shorter phrase, and no item gains a technique.
  - **Dates known only to the month.** Of OpenAI's 26 items, 23 are dated only to the month. Their disclosure titles,
    the source dates in the feed and the page's list of named operations had shown the first of the month as a full
    date. They now show the month.
  - **Operators that Meta names.** Three networks now carry the organisation that Meta holds responsible: Inter-Services
    Public Relations (UT-META-280d1c57e3), Ruposters (UT-META-1da3c42858) and the International Union of Virtual Media
    (UT-META-8a141ee28c). A named operator makes the stated level of the origin high. The Pakistani and Iranian networks
    had read moderate. The Doppelganger report (UT-META-27d0708765) also names YUS-Media, a public relations firm that
    Meta says coordinated one campaign with ANO Dialog. Two more networks carry an organisation that Meta only links to
    them: the Gagauz Executive Committee (UT-META-d4c173f935) and RT (UT-META-d499c2a47b).
  - **Meta's figures.** Each audience keeps its own number of followers. An entry had shown only the first number that
    Meta gives. On 12 of the 18 networks with a number, at least one more was missing. The Pakistan network now shows the
    23 Facebook accounts, 8 Pages and 14 Instagram accounts that Meta removed, and their followers. The two reports that
    cover several campaigns (UT-META-27d0708765 and UT-META-d499c2a47b) show the figures of each campaign, where they had
    shown none.
  - **Targets in Meta's text.** Eight networks gain target countries that the text of Meta's file states and Meta's table
    leaves out. Five of them had shown only a region.
- **`undertow-1.0` (14 Nov 2026).** First version.
