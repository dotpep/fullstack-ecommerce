from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse, JsonResponse
from django.urls import reverse
from django.contrib import messages
from django.views.decorators.http import require_POST
from decimal import Decimal
import uuid
from django.contrib.admin.views.decorators import staff_member_required
from django.template.loader import render_to_string
from django.templatetags.static import static
import weasyprint

from cart.cart import Cart

from .forms import ShippingAddressForm
from .models import Order, OrderItem, ShippingAddress

from django.conf import settings

# payment api
import stripe
from yookassa import Payment, Configuration

# type hinting
from django.http import HttpRequest


# Stripe configuration
stripe.api_key = settings.STRIPE_SECRET_KEY
stripe.api_version = settings.STRIPE_API_VERSION

# Yookassa configuration
Configuration.account_id = settings.YOOKASSA_SHOP_ID
Configuration.secret_key = settings.YOOKASSA_SECRET_KEY


# NOTE: I am using (login_url='account:login') because I am named it account app not default django login names that is accounts 
 # if I am name it accounts (default login required redirect), wouldn't write @login_required(login_url='account:login') instead just @login_required
 # This is mistake and you must consider to name your account app (accounts) read more about this: https://docs.djangoproject.com/en/5.0/topics/auth/default/
@login_required(login_url='account:login')
def shipping_view(request: HttpRequest):
    try:
        shipping_address = ShippingAddress.objects.get(user=request.user)
    except ShippingAddress.DoesNotExist:
        shipping_address = None

    form = ShippingAddressForm(instance=shipping_address)

    if request.method == 'POST':
        form = ShippingAddressForm(request.POST, instance=shipping_address)
        if form.is_valid():
            shipping_address = form.save(commit=False)
            shipping_address.user = request.user
            shipping_address.save()
            return redirect('payment:checkout')
    context = {'form': form}
    return render(request, 'shipping/shipping.html', context)

@login_required(login_url='account:login')
def checkout_view(request: HttpRequest):
    if not len(Cart(request)):
        return redirect('cart:cart-view')
    address = ShippingAddress.objects.filter(user=request.user).first()
    if address is None or not ShippingAddressForm(
        {field: getattr(address, field) for field in ShippingAddressForm.Meta.fields},
        instance=address,
    ).is_valid():
        return redirect('payment:shipping')
    return render(request, 'payment/checkout.html', {
        'form': ShippingAddressForm(instance=address),
    })


@login_required(login_url='account:login')
@require_POST
def complete_order(request: HttpRequest):
    cart = Cart(request)
    if not len(cart):
        return redirect('cart:cart-view')
    payment_type = request.POST.get('stripe-payment', request.POST.get('yookassa-payment'))
    if payment_type not in ('stripe-payment', 'yookassa-payment'):
        return JsonResponse({'error': 'Unsupported payment type'}, status=400)
    address = ShippingAddress.objects.filter(user=request.user).first()
    form = ShippingAddressForm(request.POST, instance=address)
    if not form.is_valid():
        return render(request, 'payment/checkout.html', {'form': form}, status=400)
    shipping_address = form.save(commit=False)
    shipping_address.user = request.user
    shipping_address.save()
    total_price = cart.get_total_price()

    order = Order.objects.create(
        user=request.user, shipping_address=shipping_address, total_price=total_price,
    )
    line_items = []
    for item in cart:
        OrderItem.objects.create(
            order=order, product=item['product'], price=item['price'],
            quantity=item['qty'], user=request.user,
        )
        line_items.append({
            'price_data': {
                'unit_amount': int(item['price'] * Decimal(100)),
                'currency': 'usd',
                'product_data': {'name': item['product'].title},
            },
            'quantity': item['qty'],
        })
    if payment_type == 'stripe-payment':
        try:
            session = stripe.checkout.Session.create(
                mode='payment',
                success_url=request.build_absolute_uri(reverse('payment:payment-success')),
                cancel_url=request.build_absolute_uri(reverse('payment:payment-fail')),
                line_items=line_items,
                client_reference_id=order.id,
            )
        except stripe.error.StripeError:
            order.delete()
            messages.error(request, "Could not open Stripe checkout. Please try again.")
            return redirect('payment:checkout')
        return redirect(session.url)
    payment = Payment.create({
        "amount": {"value": str(total_price * 93), "currency": "RUB"},
        "confirmation": {
            "type": "redirect",
            "return_url": request.build_absolute_uri(reverse('payment:payment-success')),
        },
        "capture": True, "test": True, "description": "Товар в корзине",
    }, uuid.uuid4())
    return redirect(payment.confirmation.confirmation_url)


def payment_success(request: HttpRequest):
    for key in list(request.session.keys()):
        if key == 'session_key':
            del request.session[key]
    return render(request, 'payment/payment_success.html')


def payment_fail(request: HttpRequest):
    return render(request, 'payment/payment_fail.html')


@staff_member_required
def admin_order_pdf(request: HttpRequest, order_id):
    try:
        order = Order.objects.select_related('user', 'shipping_address').get(id=order_id)
    except Order.DoesNotExist:
        raise Http404("Order does't exits or find")
    html = render_to_string('payment/order/pdf/pdf_invoice.html', {'order': order})
    response = HttpResponse(content_type='application/pdf')
    response['Content-Dispposition'] = f"filename=order_{order.id}.pdf"
    css_path = static('payment/css/pdf.css').lstrip('/')
    # css_path = 'static/payment/css/pdf.css'
    stylesheets = [weasyprint.CSS(css_path)]
    weasyprint.HTML(string=html).write_pdf(response, stylesheets=stylesheets)
    return response
