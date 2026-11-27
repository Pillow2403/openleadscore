# ADR-0012: Fit exclusions: verified fit values can exclude a lead, declared in the ruleset

- Status: Accepted
- Date: 2026-11-22

## Context

The original system excluded a contact as `competitor` when the voted LLM answer said the website
belongs to a competitor manufacturer itself (its R-21; BL-028). Until now an exclusion reason could
only come with the lead (`LeadScoringInput.exclusion_reason`, set by normalize), and a fit value
could only add points. The rule must be data, so another profile can exclude on its own fit fields
without new code (ADR-0003), and it must stay out of the fit stage, which only finds facts
(ADR-0002).

## Decision

- A ruleset may declare `fit_exclusions`: an ordered list of `{reason, when}`. `reason` must be one
  of the ruleset's `exclusions`; `when` is a fit-rule condition (no `total_gte`).
- The scorer applies them: when the lead has no exclusion reason of its own, the first fit
  exclusion whose condition holds on the known values (verified, enabled fields) excludes the lead
  with its reason. The lead's own reason always wins. An unknown value never matches `field_in`.
- `fit_exclusions` is part of `ruleset_version`.
- `wig_wholesale` declares one: `competitor_site` = `yes` gives `competitor` (R-08).

## Consequences

- Excluding on a fit fact needs no code; a profile can add rules such as excluding a business type.
- The scored output carries the reason, so a fit exclusion looks the same as a normalize exclusion
  to labels and sinks.
- The original system's fixed competitor domain list stays a normalize exclusion (BL-049), applied before
  any LLM call, as in the original.
