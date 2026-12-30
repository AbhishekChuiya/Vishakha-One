"""Privacy notice and consent (P1-49): a signed-in employee must accept the current notice once; a new version asks again."""
from django.conf import settings
from django.http import JsonResponse
from django.shortcuts import redirect
from django.utils.http import urlencode

EXEMPT = ("/static/", "/media/", "/push/", "/csrf/", "/healthz", "/i18n/", "/pwa-check", "/offline/", "/service-worker.js", "/favicon", "/saml/", "/sso/",
          "/accounts/", "/content-manager/", "/admin/", "/consent/", "/privacy/", "/notifications/feed", "/search/suggest", "/presence/")


def needs_consent(user):
    from .models import ConsentRecord, PrivacyNotice
    if not user.is_authenticated or not user.is_active:
        return False
    return not ConsentRecord.objects.filter(user=user, version=PrivacyNotice.current().version).exists()


class ConsentMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if getattr(settings, "VONE_REQUIRE_CONSENT", False) and not request.path.startswith(EXEMPT):
            try:
                blocked = needs_consent(request.user)
            except Exception:
                blocked = False                      # never lock people out because of a database hiccup
            if blocked:
                if request.method != "GET" or request.headers.get("x-requested-with") == "XMLHttpRequest":
                    return JsonResponse({"ok": False, "error": "consent"}, status=403)
                return redirect(f"/consent/?{urlencode({'next': request.get_full_path()})}")
        return self.get_response(request)
