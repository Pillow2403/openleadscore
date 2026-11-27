"""Generic words that mark the related pages of any business website, by page kind and language.

Industry words (for example "wig" for a shop page) belong in the ruleset (`page_scan.link_words`)
and are added to these. Language "*" applies in every region; a language code applies in regions
that list that language. Words are matched as lower-case substrings of the decoded URL path or of
the link text, so "über uns" only matches link text and "uber-uns" only matches paths.
"""

LINK_KINDS = ("about", "brands", "shop", "services")
"""Page kinds, in the order a link is classified."""

ANY_LANGUAGE = "*"

GENERIC_LINK_WORDS: dict[str, tuple[tuple[str, tuple[str, ...]], ...]] = {
    "about": (
        (
            ANY_LANGUAGE,
            (
                "about",
                "our-story",
                "who-we-are",
                "team",
                "uber-uns",
                "ueber-uns",
                "über-uns",
                "wir",
                "a-propos",
                "qui-sommes-nous",
                "notre-histoire",
                "nosotros",
                "quienes-somos",
                "sobre",
                "chi-siamo",
                "over-ons",
                "om-oss",
                "o-nas",
                "会社概要",
                "について",
            ),
        ),
        ("de", ("über uns", "ueber uns", "unternehmen")),
        ("fr", ("à propos", "a propos", "qui sommes", "notre équipe")),
        ("it", ("chi siamo", "la nostra storia")),
        ("es", ("sobre nosotros", "quiénes somos", "quienes somos")),
        ("nl", ("over ons",)),
        ("pl", ("o nas", "o firmie", "o-firmie")),
    ),
    "brands": (
        (ANY_LANGUAGE, ("brand", "marken", "marque", "marca", "merk", "ブランド")),
        ("de", ("hersteller",)),
        ("fr", ("marques",)),
        ("it", ("marchi",)),
        ("es", ("marcas",)),
        ("nl", ("merken",)),
        ("pl", ("marki", "producenci")),
    ),
    "shop": (
        (ANY_LANGUAGE, ("shop", "store", "product", "collection", "catalog", "商品")),
        ("de", ("produkte", "kollektion")),
        ("fr", ("boutique", "produits")),
        ("it", ("prodotti", "collezion")),
        ("es", ("tienda", "productos", "colecci")),
        ("nl", ("winkel", "producten", "collectie")),
        ("pl", ("sklep", "produkty", "kolekcj")),
    ),
    "services": (
        (ANY_LANGUAGE, ("service", "leistung", "prestation", "servicio", "servizi", "diensten")),
        ("de", ("dienstleistung", "beratung")),
        ("fr", ("nos soins",)),
        ("es", ("servicios",)),
        ("nl", ("behandeling",)),
        ("pl", ("usługi", "uslugi", "oferta")),
    ),
}
