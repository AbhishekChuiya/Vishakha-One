from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from portal import auth_views, pwa_views, health, media_views

urlpatterns = [
    # Health check for the watchdog (no data, no login)
    path("healthz/", health.healthz, name="healthz"),

    # PWA and readiness endpoints
    path("pwa-check/", pwa_views.readiness, name="pwa_readiness"),
    path("offline/", pwa_views.offline, name="pwa_offline"),
    path(
        "manifest.webmanifest",
        pwa_views.manifest,
        name="pwa_manifest",
    ),
    path(
        "service-worker.js",
        pwa_views.service_worker,
        name="pwa_service_worker",
    ),

    # Language switch (English / Hindi)
    path("i18n/", include("django.conf.urls.i18n")),

    # Django administration
    path("admin/", admin.site.urls),

    # Company SSO endpoints. These exact paths are registered in Microsoft Entra
    # (Identifier .../saml/metadata/ and Reply URL .../sso/saml/acs/); do not rename them.
    path("saml/metadata/", auth_views.sso_metadata, name="sso_metadata"),
    path("sso/saml/acs/", auth_views.sso_acs, name="sso_acs"),

    # Employee authentication
    path("accounts/", include("portal.auth_urls")),

    # Existing Content Manager: kept separate
    path(
        "content-manager/",
        include("contenthub.manager_urls"),
    ),

    # Existing Vishakha One portal
    path("", include("portal.urls")),
]

# Uploaded files: signed-in people only, in debug and in production (VAPT WAPT-01).
urlpatterns += [path("media/<path:path>", media_views.serve, name="media")]