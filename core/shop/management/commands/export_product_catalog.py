import json

from django.core.management.base import BaseCommand

from shop.models import ProductProxy


class Command(BaseCommand):
    help = "Export available product descriptions as input for the Similar products notebook."

    def handle(self, *args, **options):
        products = ProductProxy.objects.select_related("category").order_by("slug")
        self.stdout.write(json.dumps([
            {
                "slug": product.slug,
                "title": product.title,
                "brand": product.brand,
                "category": product.category.name,
                "description": product.description,
            }
            for product in products
        ], ensure_ascii=False, indent=2))
