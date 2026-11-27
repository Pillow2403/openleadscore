# ADR-0013: Domain exclusions in the ruleset, generic domain lists in code

- Status: Accepted
- Date: 2026-11-22

## Context

The original excluded a contact as `competitor` when one of its domains (email or website) was a
competitor manufacturer's domain or a subdomain of one, before any research, and refused to follow
a website that redirected to such a domain, to a platform (social network, directory, booking site,
marketplace, link-in-bio) or to a personal email provider (BL-049, BL-033). ADR-0012 put verified
fit values that exclude a lead in `fit_exclusions`; this check needs no fit value and must act
before the fetch.

## Decision

- A ruleset may declare `domain_exclusions`: an ordered list of `{reason, domains}`. `reason` must
  be one of the ruleset's `exclusions`; each domain also matches its subdomains; a domain may appear
  in one rule only. It is part of `ruleset_version`.
- Not in `fit_exclusions`: those are conditions on verified fit values, which exist only after the
  fetch and the LLM calls. A domain exclusion must spend no request and no call.
- Not in `exclusions`: that list declares the reasons and, for the normalize port, their order of
  precedence (the original checked internal, competitor, no contact info, test in that order).
- The research run checks the domain exclusions first for each domain (before region, cache and
  fetch); an excluded domain is reported with its reason and nothing is fetched, asked or stored.
- The redirect check of the fit fetch refuses a target listed in `domain_exclusions`
  (`redirect_to_<reason>_site`) and, as in the original, a platform, an invalid host name or a
  personal email domain (`redirect_to_platform`).
- The platform, internet-provider and free email lists are the same for every industry, so they are
  code (`normalize/domains.py`), ported verbatim. The free email list is the third-party Kikobeats
  list (MIT), shipped as package data with its notice in `NOTICE`.

## Consequences

- A profile excludes its own competitors, partners or test domains without code.
- The domain lists are reviewed like code; a change to a ruleset's `domain_exclusions` changes
  `ruleset_version`. `fit_version` does not include it: a cached result of a domain added later is
  simply not used, because the exclusion comes before the cache.
- Updating the Kikobeats list is a reviewed change of a data file, with the source commit recorded
  in the file header.
