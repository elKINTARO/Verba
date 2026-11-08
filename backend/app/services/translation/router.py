from app.core.config import settings

CHEAP = "cheap"
STRONG = "strong"

_CHEAP_MAX_CHARS = 120

_BUSINESS_SIGNALS = frozenset(
    {
        # en
        "contract", "invoice", "deadline", "payment", "agreement", "proposal",
        "budget", "quarterly", "compliance", "stakeholder", "deliverable",
        # uk
        "рахунок", "рахунк", "договір", "дедлайн", "оплат", "бюджет", "угод",
        "постачальник",
        # ru
        "договор", "соглашени", "поставщик", "накладн",
        # fr
        "factur", "contrat", "paiement", "échéance", "livrable", "devis",
        # es
        "presupuest", "acuerd", "proveedor",
        # de
        "rechnung", "vertrag", "verträg", "zahlung", "angebot", "frist", "lieferant",
        # pl
        "faktur", "umow", "płatnoś", "budżet", "ofert", "dostawca",
        # it
        "fattur", "contratt", "pagament", "scadenz", "preventiv", "fornitor",
        # nl
        "factuur", "betaling", "begroting", "offerte", "leverancier",
    }
)


def choose_tier(text: str, style: str = "auto") -> str:
    """Only `business` forces the strong model.

    That was measured, on the styles that existed then: A/B on the same sentences
    showed the strong model no better at a formal register and measurably *worse*
    at a concise one ("My head's spinning" against the cheap model's "Swamped.").
    Forcing it would have tripled the cost per message for no gain.

    `blunt` and `gentle` are on the same footing, but by default rather than by
    measurement — nobody has A/B'd them. If the tone turns out to need the strong
    model, that is a measurement to take, not a guess to encode here. Genuinely
    hard messages still reach the strong tier through length and the vocabulary
    signals below, whatever their style — and those cover every language the app
    reads, since almost nobody here writes their business in English.

    TRANSLATION_FORCE_TIER overrides all of it, for a demo where the quality gap
    matters more than the bill. Read per call rather than captured at import, so
    switching it back costs a restart and nothing else.
    """
    if settings.translation_force_tier:
        return settings.translation_force_tier
    norm = text.strip()
    if style == "business" or len(norm) > _CHEAP_MAX_CHARS:
        return STRONG
    lowered = norm.lower()
    if any(term in lowered for term in _BUSINESS_SIGNALS):
        return STRONG
    return CHEAP
