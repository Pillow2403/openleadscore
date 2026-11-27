Guide for the `wig_wholesale` example: the definitions the model follows. The scoring profile is a
wholesale supplier of wigs and hair systems, and the businesses researched are its possible
customers. Judge from the business's own website only. Code checks every answer afterwards (the
verifiers in `ruleset.yaml`); these notes say what those checks expect.

## business_type

Pick the one value that describes the business as a whole. When it could be more than one, pick
the value that most of its website is about.

- `wig_specialist`: wigs, toppers or hair systems are the main offer, for women or for everyone.
- `full_service_salon`: a hair salon with cuts, colour and styling. Wigs may be one service among
  many.
- `barbershop`: a barber for men's cuts and shaves.
- `beauty_supply`: a store that sells many kinds of beauty products, including hair products.
- `hair_loss_clinic`: a clinic that treats hair loss medically, for example with laser therapy,
  PRP or hair transplants.
- `mens_hair_system`: a center that fits hair systems or hair replacement for men only.
- `other`: a business whose website is not about hair.

## market_positioning

- `luxury_medical`: a concrete high-end or medical sign on the pages. One of:
  - a listed price of 1,200 USD or more;
  - a medical sign, such as a prescription, a physician or doctor's order, a hospital or an
    oncology or cancer center;
  - insurance together with what the business does with it, such as accepting, billing, filing
    claims or reimbursement.

  Words such as "premium" or "luxury" with none of these signs are not enough.
- `discount_budget`: a clear low-price positioning, such as clearance, "lowest prices", discount
  wigs or an outlet. A seasonal sale, a coupon or a holiday promotion alone is not one.
- `neutral`: no clear sign either way. This is the default. A business whose type is `other` is
  always `neutral`.

## competitor_brands

The brands are Aderans, Ellen Wille and Jon Renau. A brand counts only when the business sells
that brand's wigs or toppers. Examples are a brand page, products of the brand, or wording such as
"we carry", "authorized retailer" or "collection". These do not count:

- blog, news, article, post or press pages;
- a mention of the brand's training or certification only;
- a mention of the brand's care products or accessories only.

## association

True only when the business's own website clearly says it is a member of an association for hair
loss, wigs or hair replacement. The site can say so in text, or with a member link or logo.
Examples are the American Hair Loss Council and Transitions International Group. Put the
association's name in `association_name`.

## competitor_site

True only when the website belongs to Aderans, Ellen Wille or Jon Renau itself, or to one of their
branches or subsidiaries. A reseller that names a brand is not one. Put the company's name in
`manufacturer`.
