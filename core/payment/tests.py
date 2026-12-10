import re
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings

from shop.models import Category, Product
from .models import Order, ShippingAddress


class CheckoutFlowTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("buyer", password="Audit-Password-825!")
        category = Category.objects.create(name="Headsets", slug="headsets")
        self.product = Product.objects.create(
            title="Headset", slug="headset", category=category,
            brand="Demo", price=Decimal("89.00"), discount=10,
        )
        self.address = {
            "full_name": "Demo Buyer", "email": "buyer@example.test",
            "street_address": "123 Demo Street", "apartment_address": "",
            "country": "US", "city": "Boston", "zip_code": "02110",
        }

    def add_product(self):
        self.client.post("/cart/add/", {
            "action": "post", "product_id": self.product.pk, "product_qty": 1,
        })

    def test_guest_redirect_and_login_return_preserve_cart(self):
        self.add_product()
        self.assertRedirects(self.client.get("/payment/checkout/"),
                             "/account/login/?next=/payment/checkout/")
        self.assertEqual(self.client.post("/payment/complete-order/").status_code, 302)
        response = self.client.post("/account/login/?next=/payment/checkout/", {
            "username": "buyer", "password": "Audit-Password-825!", "next": "/payment/checkout/",
        })
        self.assertRedirects(response, "/payment/checkout/", fetch_redirect_response=False)
        self.assertRedirects(self.client.get("/payment/checkout/"), "/payment/shipping/")
        self.assertEqual(len(self.client.session["session_key"]), 1)

    @patch("payment.views.stripe.checkout.Session.create")
    def test_address_validation_edit_persistence_and_stripe(self, create):
        self.client.force_login(self.user)
        self.add_product()
        self.assertFalse(ShippingAddress.objects.filter(user=self.user).exists())
        self.assertEqual(self.client.post("/payment/shipping/", self.address).status_code, 302)
        edited = {**self.address, "full_name": "Updated Buyer", "stripe-payment": "stripe-payment"}
        create.return_value = SimpleNamespace(url="https://checkout.stripe.com/test")
        self.assertRedirects(self.client.post("/payment/complete-order/", edited),
                             "https://checkout.stripe.com/test", fetch_redirect_response=False)
        self.assertEqual(ShippingAddress.objects.get(user=self.user).full_name, "Updated Buyer")
        self.assertEqual(create.call_args.kwargs["line_items"][0]["price_data"]["unit_amount"], 8010)
        self.assertEqual(Order.objects.get().total_price, self.product.get_discounted_price())
        create.reset_mock()
        self.assertEqual(self.client.post("/payment/complete-order/", {
            **edited, "city": "",
        }).status_code, 400)
        create.assert_not_called()

    def test_legacy_placeholder_and_unsafe_redirect(self):
        self.client.force_login(self.user)
        self.add_product()
        ShippingAddress.create_default_shipping_address(self.user)
        self.assertRedirects(self.client.get("/payment/checkout/"), "/payment/shipping/")
        self.client.logout()
        response = self.client.post("/account/login/", {
            "username": "buyer", "password": "Audit-Password-825!", "next": "https://example.com",
        })
        self.assertRedirects(response, "/account/dashboard/")

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend", EMAIL_VERIFICATION_REQUIRED=True)
    def test_registration_actual_email_link_and_pending_message(self):
        from django_email_verification import send_email as real_send_email

        with patch("account.views.send_email", side_effect=lambda user: real_send_email(user, thread=False)):
            self.client.post("/account/register/?next=/payment/checkout/", {
                "username": "newbuyer", "email": "newbuyer@example.test",
                "password1": "New-Password-942!", "password2": "New-Password-942!",
                "next": "/payment/checkout/",
            })
        user = get_user_model().objects.get(username="newbuyer")
        self.assertFalse(user.is_active)
        response = self.client.post("/account/login/", {
            "username": user.username, "password": "New-Password-942!",
        })
        self.assertContains(response, "Please verify your email")
        self.assertEqual(len(mail.outbox), 1)
        link = re.search(r"https?://[^\s]+", mail.outbox[0].body).group()
        from urllib.parse import urlsplit
        self.assertContains(self.client.get(urlsplit(link).path), "Email verified")
        user.refresh_from_db()
        self.assertTrue(user.is_active)
        response = self.client.post("/account/login/", {
            "username": user.username, "password": "New-Password-942!",
        })
        self.assertRedirects(response, "/payment/checkout/", fetch_redirect_response=False)

    @override_settings(EMAIL_VERIFICATION_REQUIRED=False)
    @patch("account.views.send_email")
    def test_registration_without_verification(self, send):
        response = self.client.post("/account/register/?next=/payment/checkout/", {
            "username": "instantbuyer", "email": "instant@example.test",
            "password1": "Instant-Password-942!", "password2": "Instant-Password-942!",
            "next": "/payment/checkout/",
        })
        self.assertRedirects(response, "/account/login/")
        send.assert_not_called()
        self.assertTrue(get_user_model().objects.get(username="instantbuyer").is_active)
        response = self.client.post("/account/login/", {
            "username": "instantbuyer", "password": "Instant-Password-942!",
        })
        self.assertRedirects(response, "/payment/checkout/", fetch_redirect_response=False)
