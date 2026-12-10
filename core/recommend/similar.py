import logging
from functools import lru_cache

import joblib
from django.conf import settings

from shop.models import ProductProxy

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def load_model(path, modified_ns):
    try:
        return joblib.load(path)
    except Exception:
        logger.warning("Could not load the local similar-products model", exc_info=True)
        return None


def similar_products(product):
    path = settings.SIMILAR_PRODUCTS_MODEL_PATH
    try:
        model = load_model(path, path.stat().st_mtime_ns)
    except OSError:
        return []
    if model is None:
        return []

    slugs = model["slugs"]
    source = model["positions"].get(product.slug)
    if source is None:
        return []

    distances, indices = model["neighbors"].kneighbors(
        model["vectors"][source], n_neighbors=len(slugs)
    )
    ranked_slugs = [
        slugs[index] for distance, index in zip(distances[0], indices[0])
        if index != source and distance < 1 - 1e-9
    ]
    available = {
        item.slug: item for item in ProductProxy.objects.filter(slug__in=ranked_slugs)
    }
    return [available[slug] for slug in ranked_slugs if slug in available][:3]
