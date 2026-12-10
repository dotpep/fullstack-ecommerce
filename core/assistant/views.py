import json
import time

from django.http import JsonResponse
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST

from shop.models import ProductProxy
from .provider import AssistantUnavailable, ask_catalog

HISTORY_KEY = "product_assistant_history"


def render_turn(turn):
    products = ProductProxy.objects.in_bulk(turn["product_ids"])
    return {
        "message": turn["message"],
        "reply": turn["reply"],
        "products": [
            {
                "title": product.title,
                "price": str(product.get_discounted_price()),
                "image": product.full_image_url,
                "url": product.get_absolute_url(),
            }
            for pk in turn["product_ids"] if (product := products.get(pk))
        ],
    }


@never_cache
@require_http_methods(["GET", "POST"])
def messages(request):
    history = request.session.get(HISTORY_KEY, [])
    catalog_url = reverse("shop:products")
    if request.method == "GET":
        return JsonResponse({"turns": [render_turn(turn) for turn in history], "catalog_url": catalog_url})

    if len(request.body) > 4096:
        return JsonResponse({"error": "Enter a message of up to 500 characters."}, status=400)
    try:
        message = json.loads(request.body)["message"]
    except (ValueError, KeyError, TypeError):
        message = None
    if not isinstance(message, str) or not message.strip() or len(message) > 500:
        return JsonResponse({"error": "Enter a message of up to 500 characters."}, status=400)
    message = message.strip()

    now = time.time()
    recent = [when for when in request.session.get("product_assistant_requests", []) if now - when < 60]
    if len(recent) >= 12:
        return JsonResponse({"error": "Please wait a moment before sending another message."}, status=429)
    request.session["product_assistant_requests"] = [*recent, now]

    catalog = [{
        "id": product.pk,
        "title": product.title,
        "brand": product.brand,
        "category": product.category.name,
        "description": product.description[:280],
        "price_usd": str(product.get_discounted_price()),
    } for product in ProductProxy.objects.select_related("category")[:100]]
    try:
        reply, product_ids = ask_catalog(message, history, catalog)
    except AssistantUnavailable as exc:
        return JsonResponse({"error": str(exc)}, status=503)

    supplied_ids = {item["id"] for item in catalog}
    turn = {
        "message": message,
        "reply": reply,
        "product_ids": list(dict.fromkeys(pk for pk in product_ids if pk in supplied_ids))[:3],
    }
    request.session[HISTORY_KEY] = [*history, turn][-4:]
    return JsonResponse({"turn": render_turn(turn), "catalog_url": catalog_url})


@never_cache
@require_POST
def clear(request):
    request.session.pop(HISTORY_KEY, None)
    return JsonResponse({"cleared": True})
