from collections.abc import Callable, Sequence

from saleai.ai import embeddings
from saleai.config import Settings
from saleai.core.match import exact_keyword, semantic_reasons
from saleai.schemas.shop import RankedOffer, ShoppingIntent

Encoder = Callable[[Sequence[str]], Sequence[Sequence[float]] | None]


def enrich(
    results: list[RankedOffer], intent: ShoppingIntent, config: Settings, encoder: Encoder | None = None
) -> list[RankedOffer]:
    if not config.semantic_matching or config.ai_mode != "live" or not intent.keywords:
        return results
    try:
        texts = []
        for result in results:
            text = result.offer.title + " " + (result.offer.material or "")
            for keyword in intent.keywords:
                if keyword.strip() and not exact_keyword(keyword, text):
                    texts.extend([keyword, text])
        texts = list(dict.fromkeys(texts))
        if not texts:
            return results
        encoded = (encoder or embeddings.encode)(texts)
        if encoded is None or len(encoded) != len(texts):
            return results
        vectors = dict(zip(texts, encoded, strict=True))
        enriched = []
        for result in results:
            text = result.offer.title + " " + (result.offer.material or "")
            added = semantic_reasons(intent.keywords, text, vectors)
            enriched.append(result.model_copy(update={"reasons": result.reasons + added}))
        return enriched
    except Exception:
        return results
