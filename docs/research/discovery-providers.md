# Discovery providers: research notes

Checked: **2026-11-17**. Terms change; re-check before relying on any row. This is engineering research, not legal advice. Each user is responsible for complying with the terms of the provider and data license they choose.

## Summary

| Provider | Access for new users | Can we store results? | Cost | Verdict |
|---|---|---|---|---|
| OpenStreetMap (Overpass API) | Open, no account | Yes, under ODbL with attribution | Free; public server asks for light use | **Provider 1** |
| Foursquare OS Places (open dataset) | Download parquet (Hugging Face now gated: agree to share contact info) | Yes, Apache-2.0, commercial use allowed | Free | **Provider 2** |
| Google Places API (New), Text Search | Open, needs billing account | **place_id only** indefinitely; lat/lng up to 30 days; other content no caching exception | Pay per SKU, monthly free caps per SKU | **Provider 3, opt-in** |
| Google Custom Search JSON API | **Closed to new customers**; shuts down 2027-01-01 | n/a | n/a | Do not build |
| Foursquare Places API (paid) | Open, sandbox | IDs unlimited; other attributes: no caching for pay-as-you-go/sandbox | Pay as you go | Not suitable for building a lead list |
| Yelp Places (Fusion) API | Paid plans | Max 24 hours; business IDs indefinitely; commercial use needs written consent | Paid | Not suitable |
| Scraping Google SERP / third-party SERP scrapers | n/a | n/a | n/a | Not allowed (terms) |

## Details

### OpenStreetMap / Overpass
- Data license: ODbL 1.0. Users must credit OpenStreetMap and state the data is available under ODbL. Share-alike applies to derivative databases that are publicly distributed; internal use in a CRM is the normal case. Sources: https://www.openstreetmap.org/copyright/attribution-guide/ , https://wiki.openstreetmap.org/wiki/ODBL
- Public server etiquette: under ~10,000 queries and ~1 GB per day for one-off use; for anything that runs regularly divide by 100 (~100 queries, ~10 MB per day). Requests must carry a User-Agent or Referer that identifies the app. Source: https://wiki.openstreetmap.org/wiki/Overpass_API
- Design: configurable endpoint (users can point at a paid or self-hosted Overpass), one query per region/category, cache results, identify the app in User-Agent.
- Weakness: coverage of niche B2B businesses and website tags varies by country.

### Foursquare OS Places
- 100M+ global POIs, ~22 core attributes, updated monthly, Apache-2.0 for commercial use. Source: https://foursquare.com/?p=44932 , https://docs.foursquare.com/data-products/docs/places-os-data-schema
- Fields include `tel`, `website`, `email`, category ids/labels. Roughly 30% of records have a website in an independent analysis. Source: https://tech.marksblogg.com/foursquare-open-global-poi-dataset.html
- Access: Hugging Face dataset is now gated (agree to share contact info). Source: https://huggingface.co/datasets/foursquare/fsq-os-places
- Design: query parquet with DuckDB filtered by country, category and `date_closed IS NULL`; no API keys. Verify the current access path at implementation time.

### Google Places API (New), Text Search
- Text Search (New) takes a free-text query such as "shoe stores near Ottawa" and returns places; requests need a field mask that drives cost. Source: https://developers.google.com/maps/documentation/places/web-service/search-textual
- Storage: place_id is exempt from caching restrictions and may be stored indefinitely; content may not be pre-fetched, cached or stored beyond the allowed exceptions. Sources: https://developers.google.com/maps/documentation/places/web-service/policies , https://developers.google.com/places/web-service/place-id
- Place IDs can be refreshed at no charge with an IDs-only Place Details request. Source: https://developers.google.com/places/place-id
- Known risk from the original project: the billing account could not be activated from Vietnam.
- Design: opt-in provider, `storage_policy: ids_only`; names, addresses and websites used only within the run, not persisted. Users who need to persist Google data must check their own agreement.

### Google Custom Search JSON API
- Closed to new customers; existing customers have until 2027-01-01. Sources: https://developers.google.com/custom-search/v1/overview (via https://www.firecrawl.dev/blog/google-search-json-api-alternative and https://brightdata.com/blog/web-data/google-search-api)

### Foursquare Places API (paid)
- Data retention: FSQ_ID and some IDs unlimited; all other attributes: no caching for pay-as-you-go and sandbox customers. Source: https://developer.foursquare.com/docs/usage-guidelines

### Yelp Places (Fusion) API
- Content may be cached up to 24 hours; business IDs may be stored indefinitely. Source: https://rapidapi.com/blog/yelp-fusion-api-profile-pull-local-business-data/
- Pricing moved to paid tiers in 2024. Source: https://techcrunch.com/2024/08/02/yelps-lack-of-transparency-around-api-charges-angers-developers
