# Scoring rule changes

Every change to scoring behaviour (ruleset files, verifiers, fit rules, engagement points, labels,
score bounds or exclusions) is recorded here before it is merged. Architecture decisions go in
`docs/adr/` instead.

## Format

Each entry uses the next free code, `R-01`, `R-02`, and so on, newest first:

```markdown
### R-xx: <short title>

- Date: YYYY-MM-DD
- Change: what changed (ruleset, rule ids, before and after values)
- Reason: why it changed, with evidence (replay diff, eval result, sales feedback)
- Approved by: <name of the person who approved it>
```

## Entries

### R-18: Public wig_wholesale example with a generated prompt and a new guide

- Date: 2026-11-27
- Change: `rulesets/examples/wig_wholesale/` no longer has `prompt.md` (R-17's template), and
  its `guide.md` is replaced. The `llm` section has no `template` or `guide` any more: the
  prompt is generated (`generated_v2`, ADR-0020) from the ruleset and a new English `guide.md`,
  written for the public example from the public ruleset alone (allowed values, verifiers and
  their parameters, keywords). `market_positioning` (field `segment`) declares `default: neutral`,
  as the field's verifiers already did (`accept_without_evidence`, `default_when_known`).
  `wig_wholesale_discovery` now inherits `description`, which opens the generated prompt, so
  both profiles still share one `fit_version` and one research cache. `fit_version` of both:
  US `e4694a3b…` → `3124ce2d…`, EU `1e02ee69…` → `b32fb447…`. `ruleset_version` unchanged for
  both (`397a87ef…`, `7af85113…`): questions, values, verifiers, points and labels are the same.
  The exact prompt is a test snapshot, `tests/fixtures/wig_wholesale/expected_instructions.md`.
- Reason: the public example does not publish the original system's prompt or guide (owner
  decision). Production parity is kept via the private local overlay of R-17, unchanged by this
  entry: its `fit_version` is still US `bcc02bac…`, EU `3d444bda…`, and the LLM parity harness
  loads it. Answers of the public example may differ from the original system's, because the prompt and
  guide differ; its quality is not measured yet.
- Approved by: owner, 2026-11-27

### R-17: Public example decoupled from production text (company name removed)

- Date: 2026-11-27
- Change: `rulesets/examples/wig_wholesale/prompt.md` no longer names a company: the
  security rule that lists who may not give instructions through web content says "the seller"
  instead. No other text, question, value, verifier or point changes. The prompt is a fit-stage
  input, so `fit_version` changes for `wig_wholesale` (US `bcc02bac…` → `e4694a3b…`, EU
  `3d444bda…` → `1e02ee69…`) and for `wig_wholesale_discovery`, which inherits its `llm`
  section; research cached under the old versions is not reused by the example. The
  `ruleset_version` of both is unchanged, so scores and labels from the same fit results are
  the same.
- Reason: the example ships in the public repository and in the wheel. Production parity is kept
  via a private local overlay: a gitignored ruleset under `rulesets/local/` that extends
  `wig_wholesale` with the production prompt verbatim has the old `fit_version` (US
  `bcc02bac…`, EU `3d444bda…`) and is what the LLM parity harness now loads; its main mode
  shows 0 mismatches in 2,466 cases, and each deviation mode matches its stored baseline. See
  [writing-a-ruleset.md](writing-a-ruleset.md#keeping-your-companys-prompt-private).
- Approved by: owner, 2026-11-27

### R-16: Company exclusions for source leads (internal, test, existing_customer)

- Date: 2026-11-27
- Change: new ruleset section `company_exclusions` (ADR-0021), applied by `sources/leads.py` to
  leads from a CRM or a leads file, in the original system's order: `internal`, the domain exclusions,
  `no_contact_info`, `test`, then `existing_customer`. Example rulesets keep the lists empty;
  `specialty_coffee_wholesale` now lists `internal`, `no_contact_info`, `test` and
  `existing_customer` in `exclusions` (its ruleset_version changes, its fit_version does not).
  Differences from the original, on purpose: `internal` checks every domain of the lead (emails,
  website, `domain`, with subdomains), not only the email domains, as the domain exclusions
  already do; `test` matches the company name against patterns, and emails against patterns
  (every email must match) instead of exact test domains; `existing_customer` comes from the
  lead's own status, because this framework has no customer records to match yet (the original system's
  dedupe is BL-001). `wig_wholesale` and `wig_wholesale_discovery` are unchanged: no
  `company_exclusions` values, same ruleset_version and fit_version.
- Reason: BL-069. Company data is per user and must stay out of the repository; the owner
  approved logic in the schema and values in the user's file. Evidence: tests for every list,
  pattern and order case; scoring harness `--full` result in the PR.
- Approved by: owner (BL-069 brief, 2026-11-27)

### R-15: Warm from 35 in wig_wholesale_discovery

- Date: 2026-11-26
- Change: `rulesets/examples/wig_wholesale_discovery/ruleset.yaml` declares its own `labels`:
  those of `wig_wholesale` with Warm at `total_gte: 35` instead of 40. Excluded, Needs Review, Hot
  (60 and a hair-industry business type) and Cold are unchanged. `ruleset_version` of the profile
  becomes `7af85113b4b9acb88cab8afbdb48f0f9ec79bb8a82f665f71166c6c1d99f0884`; its `fit_version`
  is still that of `wig_wholesale` (US `bcc02bac…`, EU `3d444bda…`, now locked by a test), so the
  research cache is shared as before. `wig_wholesale` is unchanged (`ruleset_version`
  `397a87ef…`).
- Reason: a reachable wig shop that sells no competitor brand reaches at most 39 points
  (wig_specialist 25, online store 8, email 6), so it could only be Warm with a luxury segment or
  two places. On the first large run (US-NY, 542 domains) no lead scored between 35 and 39, so no
  label changes there.
- Approved by: owner, 2026-11-26

### R-14: Readiness trusts only real addresses and real store links

- Date: 2026-11-26
- Change: two readiness signals of `readiness/signals.py`, through the checks of
  `readiness/checks.py`; page selection, page classification, the model input and Fit are
  unchanged.
  - `has_email` skips placeholder addresses (domains `example.com`, `example.org`, `example.net`,
    `domain.com`, `mysite.com`, `email.com`, `yourdomain.com`; `user@`, `name@`, `you@`, `your@`,
    `yourname@`, `email@` at a template domain such as `yourcompany.com` or `company.com`),
    error-tracking keys (`sentry.io`, `sentry.wixpress.com`, `sentry-next.wixpress.com` and their
    subdomains) and malformed addresses (a repeated top-level domain such as `gmail.com.com`, or
    text glued after a free email provider's domain such as `gmail.comtel`; a country code such
    as `yahoo.com.sg` is kept). A phone number (`555-0123`, `(401) 555-0123`) or a ZIP code (5
    digits or more) glued before an address is cut off. The evidence is the first trusted address.
  - `has_online_store` counts a link of kind "shop" only when it is on the lead's domain or its
    redirect target (or a subdomain) and shows a store: a whole path segment `shop`, `store`,
    `cart`, `checkout`, `products`, `product` or `collections` (a page extension such as `.html`
    aside), a platform product path segment (`product-category` of WooCommerce, `product-page`
    of Wix Stores), or a `shop.` or `store.` subdomain. "shop" inside another word or segment
    (`/barbershop`, `/barber-shop`, `/our-shop`, `/shopping`, `/store-policy`) does not count.
  - `ReadinessFacts` gains `site_domains` (the lead's domain and the snapshot's redirect target).
- Reason: on the first large run (US-NY, 2026-11-26) 57 of 281 email signals came only from
  placeholder or tracking addresses (`user@domain.com`, `<key>@sentry.wixpress.com`), and at least
  13 of 110 online stores came from "shop" inside "barbershop" or "barber-shop". Scored again
  offline (no fetch, no LLM call): online store 110 → 71, email 281 → 228, phone only 45 → 58,
  needs_contact 211 → 251; no label changed. Links lost that may be real stores (`/online-store`,
  `/shop-now`, `/poi-shop`, `/products-1`, `/stores`, `/category/all-products`) were reported to the
  owner. The scoring harness on `wig_wholesale` is unchanged (0 mismatches outside the R-02 cases).
- Approved by: owner, 2026-11-26
- Addendum (owner, 2026-11-26): two store signs beyond the owner's first list are approved as
  part of R-14: a `shop.` or `store.` subdomain of the business's own domain, and the platform
  product path segments `product-category` (WooCommerce) and `product-page` (Wix Stores).

### R-13: Booking platforms that salons use instead of a website of their own

- Date: 2026-11-24
- Change: six domains join the platform list in code (`normalize/domains.py`, shared by every
  industry): `glossgenius.com`, `getsquire.com`, `setmore.com`, `as.me`, `acuityscheduling.com`
  and `zenoti.com`. A shop's page there is the platform's subdomain or path, so such a domain in
  the domains file is not researched (`no_company_website`, R-10) and a redirect to one is refused
  (`redirect_to_platform`, R-09). A shop's own domain pointing to one of them never matches.
  Website builders where a shop may use its own domain (Wix, Squarespace, Square Online) are not
  added. Each entry names its source and the date it was checked.
- Reason: salons in the OpenStreetMap data of US-NY (2026-11-24) list booking pages as their
  website: three GlossGenius sites, one Squire page, one Setmore page. `vagaro.com`, which the
  owner saw in the NY dry run (a NY barbershop redirecting to a booking platform), was already
  on the list with `styleseat.com`, `booksy.com`, `fresha.com` and `schedulicity.com`; that
  domain was reported as
  `blocked` because the redirect target answered HTTP 403, and a blocked home page is reported
  before its redirect target is checked, as in the original. This entry does not change that order.
- Approved by: owner, 2026-11-24

### R-12: A hung DNS lookup no longer makes the lookups of other hosts fail

- Date: 2026-11-24
- Change: the fit fetch looks up each host in a thread of its own, and the 5-second limit starts
  when that lookup starts (`enrich/fit/fetch/http.py`). The original, ported as is, submitted
  every lookup to one shared pool of 8 threads and waited 5 seconds for the result, queue time
  included. A dead domain can make `getaddrinfo` hang for about 30 seconds, and a lookup that
  timed out kept its thread, so with 8 parallel workers a few dead domains held every thread and
  the lookups queued behind them failed as `dns` without being sent. Lookups that answer within
  the limit, and dead domains, give the same result as before; only the queueing is gone.
- Reason: the first large dry run (542 public OpenStreetMap domains of US-NY, 2026-11-24) failed
  369 domains as `dns`, in whole minutes where every domain failed; looked up again one at a time
  (DNS only, no page fetched), 28 of a random 30 of them resolved. The fetch differential test
  and the parallel check are unchanged (0 mismatches); a test reproduces the failure with
  fictional hosts.
- Approved by: owner, 2026-11-24

### R-11: New profile wig_wholesale_discovery (readiness replaces engagement for discovered leads; weights are an untested hypothesis)

- Date: 2026-11-24
- Change: new ruleset `rulesets/examples/wig_wholesale_discovery/ruleset.yaml` (ADR-0016),
  `ruleset_version` `3c85ad9f8bf80807713c95517347f948884788cb5a37ec1b773cc41657636905`. It extends `wig_wholesale` and keeps every fit section, fit rule, group, score bound,
  domain and fit exclusion, label and threshold, so its `fit_version` is the same (US
  `bcc02bac…`, EU `3d444bda…`) and it shares the research cache. Differences:
  - `engagement` removed; `readiness` added, at most 20 points: R-ONLINE-STORE
    `has_online_store` +8; R-EMAIL `has_email` +6 or, without an email, R-PHONE `has_phone` +3
    (exclusive group `contact`); R-LOCATIONS `location_count_gte` (min 2) +6.
  - Flag `needs_contact` when there is neither an email nor a phone. The lead is scored and
    labelled as usual; `no_contact_info` is not in this profile's `exclusions` (the other reasons
    and their order are those of `wig_wholesale`).
  - `wig_wholesale` is unchanged: `ruleset_version`
    `397a87efa135551bd2cfda794b52b26b4abed596646340806c74f4c837b27ad5` and both `fit_version`s
    are the same as before (tested).
- Reason: leads found through discovery (BL-005) have no engagement events, so under
  `wig_wholesale` their engagement is always 0 and the score cannot rank reachable, established
  shops above others. The weights are an untested hypothesis, not evidence: they will be checked
  against the promotion rate by label once sales has contacted discovered leads (BACKLOG). The
  scoring harness on `wig_wholesale` is unchanged (0 mismatches outside the R-02 cases).
- Approved by: owner

### R-10: Input domains that are not a shop's own website

- Date: 2026-11-22
- Change: the research run skips a domain of the domains file that is a platform (the original system's
  37 platform domains or a subdomain of one) or a personal email domain (Kikobeats list plus the
  original's 75 extra domains, exact; the original system's 34 internet-provider suffixes, with
  subdomains), after a leading "www." is removed. Such a domain is reported
  `no_company_website`, after the domain exclusions and before region and cache; nothing is
  fetched, asked or stored, and the summary counts it on its own line. The lists are those of R-09
  (`normalize/domains.py`), unchanged. The check (`not_company_website`) also accepts a URL with
  scheme, path, query or port, for discovery (BL-005). `ruleset_version` and `fit_version` are
  unchanged.
- Reason: the original never chose such a domain to research (`website_domain` drops platforms,
  and personal email domains are never a business domain), but `ols research` took the domains
  file as given and fetched them (BL-050). Discovery providers such as OSM often give a social
  network page as a shop's website. Evidence: the R-09 domain harness gains a group of 3,916
  domains file lines (3,442 domains after `read_domains`) built from every list (platforms,
  internet-provider suffixes, the extra and 300 sampled Kikobeats free email domains, competitors
  and fictional shops, each with subdomain, "www.", upper-case and lookalike variants), run with
  and without a cached result: `no_company_website` exactly for the 1,030 platform and personal
  email domains, 0 mismatches, none of them requested. With the check removed, those 1,030
  domains mismatch (3,090 checks) and nothing else does. Every other harness group is unchanged:
  domains 299,090 cases, fetch 419,474 and 397,874 cases, 20 parallel worlds (now with platform
  and personal email domains), all 0 mismatches.
- Approved by: owner

### R-09: Port of competitor domains and redirect checks

- Date: 2026-11-22
- Change: `wig_wholesale` gains the ruleset section `domain_exclusions` (ADR-0013) with one rule:
  reason `competitor`, domains aderans.co.jp, aderans.com, aderans.se, hairclub.com, bosley.com,
  ellen-wille.de, jonrenau.com, copied from the original system's `COMPETITOR_DOMAINS`. A domain matches
  when it is listed or a subdomain of a listed domain. The research run checks it first for each
  domain, before region, cache and fetch: an excluded domain is reported `excluded` with its
  reason; nothing is fetched, asked or stored. The fit fetch now refuses a redirect, as the
  original's `redirect_problem`: a target listed in `domain_exclusions` gives
  `redirect_to_competitor_site`; a target that is not a valid host name, is a platform (the
  original's 37 platform domains, with subdomains) or a personal email domain (Kikobeats list plus
  the original system's 75 extra domains, exact; the original system's 34 internet-provider suffixes) gives
  `redirect_to_platform`. A refused redirect is a failed result, cached like any failed result.
  `ruleset_version` changes from
  `8ff8678fc81ce42911ca1b3d7dbf860ff893556b0a51e0919ef036a7bf8c4432` to
  `397a87efa135551bd2cfda794b52b26b4abed596646340806c74f4c837b27ad5` (new section).
  `fit_version` is unchanged.
- Differences from the original, kept on purpose or left for later:
  - The original applied the list in normalize to every email domain, candidate domain and
    website of a contact, after `internal` and before `no_contact_info` and `test`. Normalize is
    not ported yet; here the list is applied to the research domain. The ruleset's `exclusions`
    order (internal, competitor, no contact info, test) keeps the original precedence for that
    port.
  - A platform or personal email domain written in a domains file is still researched; the
    original never chose one as a research domain (BL-050).
  - The original system's platform list has no website builders; ported as is.
  - The target's home page is fetched before the redirect check, as in the original, so a target
    whose home page fails reports that failure instead.
  - A cached `ok` result of a domain that now redirects to a listed domain is used until it
    expires, as in the original.
  - The original skipped the Google rating for competitor sites; the rating is not ported
    (BL-051).
- Reason: BL-049, BL-033. Owner decision: a subsidiary of a competitor brand is a competitor.
  Evidence: differential tests of the copied original code against openleadscore on fictional
  data (`*.example`, listed names without network calls), 0 mismatches. Domains: 299,090 cases
  (list constants, 130,433 redirect targets on both checks, 820 list entries, 10,000 random
  targets on both checks, research-run order with cached rows, scoring 7,056 exhaustive and
  10,000 random, seed fixed). Fetch: 419,474 cases including competitor, platform, personal and
  look-alike redirects. Scoring rerun of R-08 on the new ruleset: 0 mismatches outside the R-02
  cases. Deliberate mutations are detected: no subdomain match (2,129; fetch 1,104), one platform
  dropped (11), no personal check (17,821), no redirect check (29; fetch 14,488), exclusion order
  reversed (743), exclusion after region (21), exclusion after cache (42). Offline case from live
  run f97811f7: hairclub.com and bosley.com are `excluded` (competitor) in both, as in the
  original; wigs.com is Warm in both.
- Approved by: owner

### R-08: Port of competitor_site exclusion

- Date: 2026-11-22
- Change: `wig_wholesale` gains the fit field `competitor_site` (enum `yes`/`no`, not scored) and
  the new ruleset section `fit_exclusions` with one rule: `competitor_site` = `yes` after the vote
  excludes the lead with reason `competitor`, unless the lead already has an exclusion reason
  (that reason wins). The LLM answer key `competitor_site` (flag `is_competitor_site`, detail
  `manufacturer`) now answers this field instead of being kept as given; the structured-output
  schema sent to the model is unchanged. Verifiers, as the original system's `_flag`: `min_confidence`
  0.6 (also for `no`; outside 0 to 1 is rejected), then `quote_in_page` for `yes` only, text
  quotes only (no page signals). A rejected answer is `unknown`. Vote: the value needs more than
  half of the planned runs (failed and unknown runs count against it), as for every field.
  `ruleset_version` changes from
  `b4515a2e3d7ae59d9ab1a4fdde7254b716c1baf7e5980fb94bb5e1dc046556a5` to
  `8ff8678fc81ce42911ca1b3d7dbf860ff893556b0a51e0919ef036a7bf8c4432` (new field and section; no
  score of a lead without `competitor_site` = `yes` changes). `fit_version` changes: US
  `bcc02bac7b18ba0f5495b3d17f6e93f68c928d0f9c0ac926825ef2aeae6eccb3`, EU
  `3d444bda83b31fc5b603d8a7cd38f0a84698c09f9e8c04de3898b30d82da07ab`, so cached fit results are
  researched again.
- Differences from the original, kept on purpose or left for later:
  - The original applied the rule in its run step (`apply_competitor_site`) before scoring; here
    the scorer applies `fit_exclusions`. Same order: the lead's own exclusion first.
  - The original system's first competitor layer, a fixed list of competitor domains (aderans.co.jp,
    aderans.com, aderans.se, hairclub.com, bosley.com, ellen-wille.de, jonrenau.com; exact or
    subdomain, website or email domain) checked during normalize, is not ported here (BL-049).
    So hairclub.com and bosley.com, excluded by that list in the original, are scored until then.
  - The original system's redirect-to-competitor check (BL-033) and its skip of the Google rating for
    competitor sites (the rating is disabled) are not ported here.
  - The `manufacturer` answer is kept as the value's detail when `yes` is confirmed; the original
    did not store it.
- Reason: BL-028; the original excluded such contacts (its R-21). Evidence: differential tests of
  the copied original code against openleadscore on fictional data, 0 mismatches. Verifiers and
  vote: 148,430 cases (136,286 exhaustive single runs, 2,144 exhaustive 3-run votes, 10,000
  random, seed 20261118). Scoring with the exclusion: every original scoring case times
  competitor_site yes/no/unknown, plus 10,000 random cases, comparing total, Fit, Engagement,
  label and exclusion reason. Deliberate mutations are detected. Offline case hairclub.com
  (snapshot and the 3 stored answers of live run f97811f7): runs yes / unknown (quote not on the
  page) / no, so no majority and not excluded, in both.
- Approved by: owner

### R-07: Anti-bot challenge pages are blocked

- Date: 2026-11-21
- Change: the fit fetch recognises more anti-bot challenge pages served with HTTP 200
  (`enrich/fit/fetch/antibot.py`), after the original page signs, which are unchanged. Strong
  markers, one is enough: challenge URLs after redirects (PerimeterX `PX-Show`, Cloudflare
  `/cdn-cgi/challenge-platform/`, Akamai `/_sec/cp_challenge/`, DataDome `captcha-delivery.com`);
  challenge or block page markup of PerimeterX, Cloudflare, DataDome, Akamai and Imperva; and the
  sentence "access to this page has been denied". Weak markers ("not a robot", "are you a robot",
  "are you a human", "press & hold", "human verification", "verify you are human") count only
  when the page has fewer than 1,500 characters of visible text. Such a page is `blocked`
  (`BlockedError`, no LLM call); the detail names the service, where the marker was and the
  marker. `ols research` also prints the nearly-empty count and rate, and blocked websites by
  kind (robots.txt, HTTP status, anti-bot page).
- Reason: the first real dry run (2026-11-21) showed that a PerimeterX challenge page passed the
  original signs; it would have been sent to the model and its answer cached. Evidence: fetch
  differential test rerun, 397,874 cases. Every difference from the original is on a generated
  page carrying a new marker and matches an independent oracle (4,380 sites and 632 single
  pages); every other case has 0 mismatches. Removing any marker group (URL; each vendor's
  markup; the sentence; the weak phrases) or the short-text condition makes the harness fail.
- Approved by: owner (2026-11-21)

### R-06: Fit prompt, answer schema and LLM call settings (wig_wholesale)

- Date: 2026-11-18
- Change: `rulesets/examples/wig_wholesale/` gets `prompt.md` and `guide.md`, the original
  production prompt and its fixed labeling guide, copied verbatim (replaced in the public example
  by R-17 and R-18), and an `llm` section whose answer shape reproduces the original system's structured-output
  schema key for key (`business_type`, `market_positioning` for `segment`, `competitor_brands`
  with `brand`, `association` with `is_member` and `association_name`, `competitor_site`,
  `rationale`). LLM settings are the original system's: model `gpt-6-luna`, reasoning effort `low`,
  3 calls, 4,000 output tokens, 2 retries with 2 s and 4 s waits; cache 75 to 105 days, failures
  7 days. `ruleset_version` is unchanged.
- Reason: the fit stage must give the same answers as the original (ARCHITECTURE section 17).
  Evidence: differential test of the original system's LLM code (AST-proven copies, the original system's SDK and
  Pydantic pins) against openleadscore on 41,871 fictional cases: request bodies byte for byte
  (all models, tiers, efforts, regions), parsing, retries, error classes, cost, budget, preflight
  and cache decisions; 0 mismatches. Ten deliberate bugs were all detected.
- Approved by: owner (port requested 2026-11-18; the PR awaits the owner's review)
### R-05: Charset detection for downloaded pages

- Date: 2026-11-18
- Change: the fit fetch decides the charset of a page in this order: byte order mark, non-empty
  known charset in the Content-Type header, `<meta charset>` or `<meta http-equiv>` within the
  first 2 KB, charset-normalizer detection, UTF-8 (`enrich/fit/fetch/decode.py`). Before, a
  `text/*` page without a header charset was decoded as ISO-8859-1 (the original system's `requests`
  default) and the HTML `meta` charset was ignored. Closes BL-034.
- Reason: the old default garbled accented text on UTF-8 pages served without a header charset,
  so true quotes failed the quote check; the damage is heaviest in the EU region. Evidence: fetch
  differential test rerun, every mismatch is a page without a valid header charset and with
  non-ASCII bytes; every other case has 0 mismatches (numbers in the PR).
- Extension (owner, 2026-11-19): the byte order mark comes before the header charset, as in the
  HTML standard, and the leading U+FEFF it decodes to is dropped, not counted as content. The
  original (`requests`) followed the header and kept U+FEFF, or decoded UTF-16 and UTF-32 pages
  with a wrong header charset into garbage. Evidence: for every page starting with a byte order
  mark that differs, the harness decodes the original system's side by the mark, drops the leading U+FEFF
  and gets exactly the new result.
- Approved by: owner (2026-11-18; extension 2026-11-19)

### R-04: Framework deviations from the original verifiers

- Date: 2026-11-18
- Change: two behaviours of the ported fit checks (R-03) differ from the original on purpose.
  (1) An answered value that the ruleset does not declare makes only that field `unknown` (reason
  `not_allowed`); in the original, the LLM provider's structured-output schema rejected the whole
  run. (2) An empty evidence URL is ignored, so the value has no evidence URL.
- Reason: the framework does not depend on one LLM provider's schema enforcement. With the original
  configuration neither case can occur (structured outputs only return declared values, and every
  evidence item has a page URL), so production results are unchanged.
- Approved by: owner

### R-03: Port of fit verifiers and keywords (wig_wholesale)

- Date: 2026-11-18
- Change: added `verifiers` to the LLM fields of `rulesets/examples/wig_wholesale/ruleset.yaml`, plus
  `keywords`, `regions` and `currencies`, as a 1:1 port of the original system's checks of LLM answers
  (its production set of checks). Keyword patterns are copied verbatim, in order, for every
  language. `ruleset_version` is unchanged (these sections shape fit values, not points).
  - Every field: an undeclared value becomes `unknown`; confidence below 0.6 or outside 0 to 1
    becomes `unknown`. A quote counts when, after normalization (curly quotes and no-break spaces
    folded, lower case, whitespace collapsed), it has at least 3 characters and is on the page.
  - business_type: needs evidence (the quote is not checked against the page, as in the original).
  - competitor_brands, per brand: evidence from blog or news URLs is dropped and the brand rejected
    if none is left; quotes only about training or certification (without a selling word) or only
    about care products and accessories (without a wig word; "wig care" does not count) are
    dropped, and the brand rejected if all are; a remaining quote must be on the page and name the
    brand (also "Ellen Willie"). Other brands such as Rene of Paris are not declared, so rejected.
  - association_member `yes`: a quote on the page, or one matching a link or logo signal.
  - segment: `neutral` without evidence is accepted as is; otherwise evidence is required.
    `luxury_medical` needs a found quote with a price of at least 1200 USD (inclusive), or a
    medical word, or an insurance word together with an insurance action word (checked across all
    found quotes); otherwise `neutral`. `discount_budget` whose found quotes all mention a sale and
    none a budget word becomes `neutral`. business_type `other` makes any positioning `neutral`
    (original R-39). A known business type with an unknown segment gives `neutral`, per run and
    after the vote (original R-51).
  - Voting over the planned runs (3), failed runs included: more than half, otherwise `unknown`;
    each brand needs its own majority. Agreement rate: share of companies whose runs all succeeded
    and gave the same business type.
  - Regions: `US` (English, dollar prices; the original production behaviour) and `EU` (English
    plus German, French, Italian, Spanish, Dutch and Polish keywords; EUR, GBP, CHF, SEK, NOK, DKK,
    PLN and CZK prices at the fixed ECB rates of 2026-10-30; the original system's European trial).
  - Differences from the ARCHITECTURE section 7 draft, all resolved in favour of the original system's code
    (sections 7 and 8 updated): no `membership_claim` keyword check (the original checks only that
    the quote is on the page or matches a link or logo); the luxury price branch needs no human-hair
    or custom keyword (any found price from 1200 USD counts); `require_sell_context` and
    `product_type_only` are one check (`brand_sold`) with five keyword sets; added checks the draft
    did not list: confidence, evidence, blog and news pages, the brand name in the quote, neutral
    without evidence, and the R-51 default.
  - Not ported: the original system's checks that production never ran (`price_threshold`,
    `redirect_other_business`, fit_v2 positioning signals; BL-031) and the `competitor_site` answer
    (BL-028).
- Reason: the fit stage must accept and reject LLM answers exactly like the original before it can
  replace it (ADR-0001). Evidence: differential test of the copied original code (verify and
  consensus, AST-identical to the source) against openleadscore on 144,208 fictional cases
  (132,750 exhaustive single-run combinations, 1,458 exhaustive three-run votes, 10,000 random
  three-run cases, seed 20261118; US and EU): 0 mismatches in final values, evidence URLs,
  rejection reasons, majority and stability flags.
- Approved by: owner

### R-02: Engagement ignores events dated after as_of

- Date: 2026-11-18
- Change: the engagement window now ends at `as_of` (inclusive). Before: the window had no upper
  bound, so events dated after `as_of` counted (R-01, as in the original code). After: an event
  counts only when `as_of - window_days <= occurred_at <= as_of`. Undated events are unchanged
  (`count_undated`, default false; `wig_wholesale` sets it to true). The ruleset file is
  unchanged apart from comments, so `ruleset_version` stays
  `b4515a2e3d7ae59d9ab1a4fdde7254b716c1baf7e5980fb94bb5e1dc046556a5`.
- Reason: in production `as_of` is the current time, so no event can be later and results do not
  change. When re-scoring at a past date (evaluation, replay) the old rule let future data leak
  into the score. Evidence: the differential test against the original scorer shows mismatches
  only in cases with at least one event after `as_of`, and 0 mismatches in every other case.
- Approved by: owner

### R-01: Initial port of production ruleset (wig_wholesale)

- Date: 2026-11-17
- Change: added `rulesets/examples/wig_wholesale/ruleset.yaml`, a 1:1 port of the original system's
  production scoring rules (ruleset_version
  `b4515a2e3d7ae59d9ab1a4fdde7254b716c1baf7e5980fb94bb5e1dc046556a5`).
  - Fit: business_type wig_specialist +25; full_service_salon, barbershop, beauty_supply,
    hair_loss_clinic +10; mens_hair_system and other 0. Competitor brands (Aderans, Ellen Wille,
    Jon Renau; distinct, unlisted brands ignored) 1 = +15, 2 or more = +25. Association member
    (yes/no) +20 once. Google rating > 4.5 (strictly) +10, disabled. Segment luxury_medical +10,
    discount_budget -15, neutral 0. Unknown values give no points.
  - Engagement: once per type within 90 days, the 90-day mark included, no upper bound; undated
    form submissions count. wholesale_form 30, pricing_page 20, catalog_download 15,
    email_click 10, email_open 5.
  - Total clamped to 0-100; Fit and Engagement are reported unclamped.
  - Exclusions: internal, competitor, no_contact_info, test, blacklisted, existing_customer,
    duplicate. Excluded leads score 0 on every part.
  - Labels in order: Excluded; Needs Review when business_type is unknown; Hot at total >= 60
    and a hair business (wig_specialist, full_service_salon, barbershop, beauty_supply,
    hair_loss_clinic); Warm at total >= 40; Cold otherwise.
  - Differences from the ARCHITECTURE section 7 draft, all resolved in favour of the original system's code
    (section 7 updated): mens_hair_system is not in `hair_industry`; associations are a yes/no
    field (+20 once), not a list; the segment rule has no `when` because "other => neutral" is a
    fit-stage rule; the pricing event key is `pricing_page`; undated form submissions count;
    `blacklisted` is an exclusion.
- Reason: first example ruleset must be identical to the production rules (ARCHITECTURE
  section 17). Evidence: differential test of the original system's scorer against openleadscore on
  755,472 fictional cases (745,472 exhaustive combinations plus 10,000 random cases, seed
  20261118): 0 mismatches in total, Fit, Engagement or label.
- Approved by: owner
