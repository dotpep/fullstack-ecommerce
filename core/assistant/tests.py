from unittest.mock import patch

from django.test import Client, TestCase
from django.urls import reverse

from shop.models import Category, Product
from .provider import AssistantUnavailable


class CatalogChatTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(name="Headsets", slug="headsets")
        self.wired = self.make_product("Wired headset", discount=25)
        self.unavailable = self.make_product("Unavailable headset", available=False)
        self.endpoint = reverse("assistant:messages")

    def make_product(self, title, **fields):
        return Product.objects.create(
            title=title, slug=title.lower().replace(" ", "-"), brand="Demo",
            category=self.category, price="40.00", **fields,
        )

    def send(self, message):
        return self.client.post(self.endpoint, {"message": message}, content_type="application/json")

    @patch("assistant.views.ask_catalog")
    def test_guest_followup_refreshes_catalog_and_uses_verified_cards(self, ask):
        ask.return_value = "Try the wired headset.", [self.wired.pk, self.unavailable.pk, self.wired.pk]
        card, = self.send("What can I buy?").json()["turn"]["products"]
        self.assertEqual(card["price"], "30.00")
        self.assertEqual(card["url"], self.wired.get_absolute_url())

        new = self.make_product("New headset")
        ask.return_value = "Try this newly listed headset.", [new.pk]
        response = self.send("Do you have another?")
        _, history, catalog = ask.call_args.args
        self.assertEqual(history[0]["message"], "What can I buy?")
        self.assertIn(new.pk, {product["id"] for product in catalog})
        self.assertNotIn(self.unavailable.pk, {product["id"] for product in catalog})
        self.assertEqual(response.json()["turn"]["products"][0]["title"], new.title)
        self.assertEqual(len(self.client.get(self.endpoint).json()["turns"]), 2)

        self.client.post(reverse("assistant:clear"))
        self.assertEqual(self.client.get(self.endpoint).json()["turns"], [])

    @patch("assistant.views.ask_catalog", side_effect=AssistantUnavailable("Please try again."))
    def test_validation_provider_failure_and_csrf(self, ask):
        self.assertEqual(self.send(" ").status_code, 400)
        self.assertEqual(self.send("a" * 501).status_code, 400)
        ask.assert_not_called()
        self.assertEqual(self.send("Find a headset").status_code, 503)
        self.assertEqual(self.client.get(self.endpoint).json()["turns"], [])
        client = Client(enforce_csrf_checks=True)
        response = client.post(self.endpoint, {"message": "Find a headset"}, content_type="application/json")
        self.assertEqual(response.status_code, 403)
