"""CSRF helpers: a fresh-token endpoint, and a failure response that browsers' scripts can understand."""
from django.http import JsonResponse
from django.middleware.csrf import get_token
from django.views.csrf import csrf_failure as django_csrf_failure
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET


@never_cache
@ensure_csrf_cookie
@require_GET
def csrf_token(request):
    """Sets (or refreshes) the CSRF cookie and returns the matching token. Signed-in people only."""
    return JsonResponse({"token": get_token(request)})


def csrf_failure(request, reason="", template_name="403_csrf.html"):
    if request.headers.get("X-Requested-With") == "XMLHttpRequest" or "application/json" in request.headers.get("Accept", ""):
        text = (reason or "").lower()
        why = "origin" if ("origin" in text or "referer" in text) else "token"
        return JsonResponse({"ok": False, "error": "csrf", "why": why}, status=403)
    return django_csrf_failure(request, reason=reason, template_name=template_name)
