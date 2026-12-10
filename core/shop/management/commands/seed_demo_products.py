import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from shop.models import Category, Product


class Command(BaseCommand):
    help = "Seed the 20 storefront demo products without changing unrelated records."

    @transaction.atomic
    def handle(self, *args, **options):
        path = Path(__file__).resolve().parents[2] / "demo_catalog.json"
        catalog = json.loads(path.read_text(encoding="utf-8"))
        for entry in catalog:
            fields = entry.copy()
            category_slug = fields.pop("category_slug")
            category_name = fields.pop("category")
            category, _ = Category.objects.get_or_create(
                slug=category_slug, defaults={"name": category_name}
            )
            slug = fields.pop("slug")
            try:
                Product.objects.update_or_create(
                    slug=slug, defaults={**fields, "category": category}
                )
            except Product.MultipleObjectsReturned as exc:
                raise CommandError(f"More than one product uses demo slug {slug}") from exc
        self.stdout.write(self.style.SUCCESS(f"Seeded {len(catalog)} demo products."))
