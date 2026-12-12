# Run the storefront locally and in GitHub Codespaces

This guide runs the Django storefront, PostgreSQL, and Nginx through Docker
Compose. Nginx serves static and uploaded media and proxies app requests to
Django on port 8000. The AI assistant calls OpenRouter, and Similar products
loads a locally generated joblib artifact.

Start the required services with the following command on either
localhost or Codespaces. Keep the explicit service names when starting Compose.

```sh
docker compose up -d --build db backend nginx
```

The seed, training, and admin commands below use temporary backend containers
with the same PostgreSQL database and model volume. They exit after completing.

The localhost flow has been verified with Compose and Playwright. The
Codespaces instructions follow the repository configuration and GitHub's port
forwarding documentation. They have not been executed in a live codespace.

## 1. Prepare the repository and environment

Locally, install Docker Engine or Docker Desktop with Docker Compose v2.
In Codespaces, open the repository on GitHub, select the branch containing the
AI shopping and checkout changes, then select **Code → Codespaces → Create
codespace**. A new codespace has its own database, volumes, and environment
file. Your laptop's ignored `.env` is not copied from Git.

In a terminal at the repository root, verify the tools.

```sh
docker version
docker compose version
git status -sb
```

If Docker is unavailable in a custom codespace, add the Docker-in-Docker
feature through **Codespaces: Add Dev Container Configuration Files**, then
rebuild the dev container and repeat the checks.

Create `.env` beside `docker-compose.yml`. Use the following template,
replacing the password and API key placeholders.

```dotenv
POSTGRES_DB=ecommerce
POSTGRES_USER=ecommerce
POSTGRES_PASSWORD=replace_with_a_local_database_password
POSTGRES_HOST=db
POSTGRES_PORT=5432

EMAIL_VERIFICATION_REQUIRED=false
DEBUG=False
EMAIL_HOST_SENDER=demo@example.com
EMAIL_HOST_APP_PASSWORD=unused_when_verification_is_disabled

STRIPE_PUBLISHABLE_KEY=pk_test_replace_with_your_key
STRIPE_SECRET_KEY=sk_test_replace_with_your_key
STRIPE_API_VERSION=2023-10-16
STRIPE_WEBHOOK_SECRET=unused_for_checkout_demo

YOOKASSA_SECRET_KEY=unused_for_stripe_demo
YOOKASSA_SHOP_ID=unused_for_stripe_demo

CELERY_BROKER_URL=redis://redis:6379/0
CELERY_RESULT_BACKEND=django-db

OPENROUTER_API_KEY=replace_with_your_openrouter_key
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
OPENROUTER_MODEL=qwen/qwen3.5-flash-02-23
```

All these settings must exist because Django reads several integrations at
startup, including Celery connection settings. Those variables can stay in
`.env` without starting Redis or Celery. Placeholder Stripe keys allow the storefront to start, but opening
Stripe checkout requires valid test keys. AI chat requires a funded OpenRouter
key. Yookassa placeholders are sufficient when using only Stripe.

New accounts can log in immediately with email verification set to false.
Existing inactive accounts still require activation. SMTP delivery is needed
if you later enable verification or order-confirmation emails.

Keep `.env` out of Git. The repository already ignores it.

## 2. Start the local demo

Run these commands from the repository root.

```sh
docker compose up -d --build db backend nginx
docker compose ps
docker compose logs --tail=40 backend
```

Startup applies existing migrations and collects static files before starting
Gunicorn. Nginx exposes the app on port 8000 and serves the collected static
files and uploaded product images.

Check Django, add the 20 realistic demo products, and generate the small model.

```sh
docker compose run --rm --no-deps -T backend python manage.py check
docker compose run --rm --no-deps -T backend python manage.py seed_demo_products
docker compose run --rm --no-deps -T backend python recommend/train_similar_products.py
curl -I http://127.0.0.1:8000/shop/
```

The seed command can be rerun without duplicating demo products. It preserves
unrelated products. Nineteen demo products are available and one is unavailable.

The training command executes the training code in
`core/recommend/train_similar_products.ipynb` using the image's installed
dependencies. It saves `/app/model-artifacts/similar_products.joblib` in the
persistent `model_artifacts` volume.

Open the storefront on your computer.

| Page | Local URL |
| --- | --- |
| Home | http://127.0.0.1:8000/ |
| Catalog | http://127.0.0.1:8000/shop/ |
| Example product | http://127.0.0.1:8000/shop/ai-demo-cloudline-wireless-gaming-headset/ |
| Cart | http://127.0.0.1:8000/cart/ |
| Admin | http://127.0.0.1:8000/admin/ |

Create an admin account interactively if needed.

```sh
docker compose run --rm --no-deps backend python manage.py createsuperuser
```

## 3. Configure the Codespaces HTTPS address

Complete sections 1 and 2 inside the codespace. The Compose binding
`127.0.0.1:8000:80` on Nginx is available to Codespaces port forwarding.

Open the **Ports** tab beside the terminal. Select **Forward a Port**, enter
`8000`, and copy its forwarded address. It normally looks like this.

```text
https://YOUR-CODESPACE-NAME-8000.app.github.dev
```

Use the exact URL shown in the Ports tab. The browser-facing address uses
HTTPS, while the service inside the codespace serves HTTP on port 8000.
Keep the forwarded service's port protocol as **HTTP**.

Add these entries to the codespace's root `.env`.

```dotenv
CODESPACE_PUBLIC_URL=https://YOUR-CODESPACE-NAME-8000.app.github.dev
DJANGO_SECRET_KEY=replace_with_a_long_random_secret
```

You can generate a secret inside the existing Compose image.

```sh
docker compose run --rm --no-deps -T backend python -c 'import secrets; print(secrets.token_urlsafe(50))'
```

The current application does not read these two variables yet. For Codespaces,
append the following block to the end of `core/project/settings.py`. It
reuses the existing `env` helper. This is a required manual configuration step
in this guide.

```python
from urllib.parse import urlsplit

codespace_public_url = env("CODESPACE_PUBLIC_URL", default="").rstrip("/")
if codespace_public_url:
    SECRET_KEY = env("DJANGO_SECRET_KEY")
    ALLOWED_HOSTS = [
        urlsplit(codespace_public_url).hostname,
        "localhost",
        "127.0.0.1",
    ]
    CSRF_TRUSTED_ORIGINS = [codespace_public_url]
    EMAIL_PAGE_DOMAIN = codespace_public_url + "/"
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
```

Django checks the browser's origin on POST requests. The trusted HTTPS origin
allows registration, login, cart operations, and chat through the forwarded
address. The proxy setting lets Django recognize forwarded HTTPS requests and
build HTTPS Stripe return URLs. Use it with the Codespaces proxy, which supplies
the forwarded scheme. [Django settings reference](https://docs.djangoproject.com/en/4.2/ref/settings/#csrf-trusted-origins)

Rebuild after editing the Python settings file. Source files are copied into
the image, so a restart alone does not include code changes.

```sh
docker compose up -d --build backend
docker compose logs --tail=40 backend
```

Open the forwarded address with `/shop/` appended. Continue the whole browser
flow on this same hostname so the cart and login session stay together.

## 4. Share the frontend on the internet

In the Codespaces **Ports** tab, right-click port **8000**, select
**Port Visibility → Public**, and copy its forwarded address. Open it in a
private browser window to confirm another visitor can reach the store.

GitHub forwards ports privately by default. An organization policy may prevent
public visibility. The forwarded URL is available while the codespace and
application are running. [GitHub port forwarding](https://docs.github.com/en/codespaces/developing-in-a-codespace/forwarding-ports-in-your-codespace?tool=webui)

Share the HTTPS URL ending in `/shop/`. The same address also serves product
pages, registration, checkout, and admin. PostgreSQL remains internal to Compose.

`DEBUG` is read from `.env` and defaults to `False`. WhiteNoise serves collected
static files through Gunicorn, so the storefront and admin styles work without
enabling Django's debug mode.
Use synthetic data, test payment keys, and a limited OpenRouter budget for
temporary public demos. Return port visibility to **Private** when finished.
A permanent production deployment needs a separate settings and serving review.

## 5. Check the customer flow

1. Open the catalog and select a product.
2. Open **Ask about products** and ask for a wireless gaming headset.
   Follow a returned card and check **Similar products** below the details.
3. Select **Add to cart**. Confirm the badge updates and the cart total is correct.
4. Select **Checkout**. As a guest, follow the registration link.
5. Register a fresh account and log in. With
   `EMAIL_VERIFICATION_REQUIRED=false`, confirmation email is skipped.
6. Fill in the shipping address. Apartment and ZIP are optional.
7. Save, review or edit the checkout address, and select **Pay with Stripe**.
8. Confirm Stripe shows **Sandbox** and the expected product and price.

For a successful sandbox payment, Stripe provides card
`4242 4242 4242 4242`, any future expiry such as `12/34`, and a three-digit CVC
such as `123`. Use these on the sandbox page. The previously verified browser
flow stops at that page. [Stripe test cards](https://docs.stripe.com/testing)

Run the regression checks inside Compose.

```sh
docker compose run --rm --no-deps -T backend python manage.py test payment assistant cart
```

Stripe's hosted sandbox page works with just the backend, PostgreSQL, and
valid Stripe test keys. This walkthrough ends at that page. Paid-order status
updates and confirmation emails require a separate webhook/background-worker
setup and are outside this three-service demo.

## 6. Update, restart, and troubleshoot

After adding or changing product descriptions, rebuild the model from the
current available PostgreSQL catalog.

```sh
docker compose run --rm --no-deps -T backend sh -c 'python manage.py export_product_catalog > /tmp/storefront-catalog.json && CATALOG_JSON=/tmp/storefront-catalog.json python recommend/train_similar_products.py'
```

Chat queries the live catalog on each message. Similar products uses the
artifact snapshot and needs this rebuild to include new product descriptions.

| Situation | Action |
| --- | --- |
| Changed only `.env` | Run `docker compose up -d --force-recreate backend`. |
| Changed Python/templates/JavaScript | Run `docker compose up -d --build backend`. |
| Browser shows 403 CSRF failure in Codespaces | Check the exact HTTPS origin, apply the settings block, rebuild, then reload the form. |
| Connection refused or 502 | Check `docker compose ps` and backend logs. Wait for Gunicorn and confirm port 8000 is forwarded. |
| Chat unavailable | Check OpenRouter key, model, credits, and connectivity. Recreate the backend after key changes. |
| Similar products missing | Run the training command and use a product included in the trained catalog. |
| Stripe fails to open | Check test keys and inspect backend logs. Placeholders cannot create checkout sessions. |
| Google font fetch warning | The existing Montserrat fetch may fail. Check page functionality separately from this font warning. |
| Docker Compose unavailable | Use a current Compose v2 installation or update the Codespaces Docker feature. |

The original localhost environment uses Podman's Docker compatibility layer.
If `docker compose` has runtime/socket errors there, use the same Compose
provider with its local socket.

```sh
export DOCKER_HOST="unix:///run/user/$(id -u)/podman/podman.sock"
docker-compose ps
```

Use the `docker-compose` spelling for the other commands in that environment.
The guide otherwise uses `docker compose` for Docker Desktop and Codespaces.

To stop services while retaining PostgreSQL, media, static files and the model
volume, run the following command.

```sh
docker compose down
```

Restart with `docker compose up -d db backend nginx`. Recheck forwarded-port
visibility after restarting a codespace. Avoid `docker compose down -v`
unless you intend to delete the persistent demo database and other volumes.
