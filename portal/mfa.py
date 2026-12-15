"""Two-step sign-in (authenticator app) for the Django admin panel at /admin/ (VAPT WAPT-02).

Anyone who opens /admin/ must, after the normal password, also give a 6-digit code from their phone's authenticator app.
* First time: a set-up page shows a key to add to the app, asks for one code to prove it works, then shows 8 one-time
  recovery codes (for a lost phone). Nobody is locked out by switching this on, because set-up needs only the password.
* After that: one code per sign-in. A code works once; wrong codes are limited.
* A Super Admin can reset someone's two-step sign-in (Content Manager > Sign-in security) if their phone is lost.
* Emergency switch: VONE_ADMIN_MFA=0 in the server environment file turns the requirement off.

The Content Manager and the employee portal are not affected.
"""
import secrets
import time

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.hashers import check_password, make_password
from django.db import transaction
from django.http import HttpResponseRedirect
from django.shortcuts import redirect, render
from django.urls import path, reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme, urlencode
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from . import totp
from .models import AdminMFA
from .ratelimit import allow, too_many

SESSION_KEY = "vone_mfa_at"
MFA_PREFIX = "/admin/mfa/"
EXEMPT = (MFA_PREFIX, "/admin/login/", "/admin/logout/", "/admin/jsi18n/")
CODES = 8


def required():
    return bool(getattr(settings, "ADMIN_MFA_REQUIRED", True))


def _device(user):
    return AdminMFA.objects.filter(user=user).first()


def _safe_next(request, value):
    value = value or ""
    if value.startswith("/admin/") and not value.startswith("//") and url_has_allowed_host_and_scheme(value, {request.get_host()}):
        return value
    return "/admin/"


class AdminMFAMiddleware:
    """Sends staff who are signed in but have not given their code to the verify (or set-up) page."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path_ = request.path_info
        if path_.startswith("/admin") and required() and not path_.startswith(EXEMPT):
            user = getattr(request, "user", None)
            if user is not None and user.is_authenticated and user.is_active and user.is_staff and not request.session.get(SESSION_KEY):
                device = _device(user)
                target = "accounts_mfa_verify" if device and device.is_active else "accounts_mfa_setup"
                return redirect(f"{reverse(target)}?{urlencode({'next': request.get_full_path()})}")
        return self.get_response(request)


def _new_recovery_codes():
    plain = [f"{secrets.token_hex(2)}-{secrets.token_hex(2)}".upper() for _ in range(CODES)]
    return plain, [make_password(c) for c in plain]


def _accept(request, device, step=None):
    request.session[SESSION_KEY] = int(time.time())
    request.session.cycle_key()
    if step:
        device.last_step = step
        device.save(update_fields=["last_step"])


def _account(user):
    return user.email or user.get_username()


@never_cache
@require_http_methods(["GET", "POST"])
def setup(request):
    if not request.user.is_authenticated or not request.user.is_staff:
        return redirect("/admin/login/?next=/admin/")
    nxt = _safe_next(request, request.GET.get("next") or request.POST.get("next"))
    device = _device(request.user)
    if device and device.is_active:
        return redirect(f"{reverse('accounts_mfa_verify')}?{urlencode({'next': nxt})}")
    if device is None:
        device = AdminMFA.objects.create(user=request.user, secret=totp.new_secret())
    error = ""
    if request.method == "POST":
        if not allow("mfa", str(request.user.pk), 8, 600):
            return too_many(request)
        step = totp.verify(device.secret, request.POST.get("code"), device.last_step)
        if step is None:
            error = "That code is not right. Check the 6-digit number in your app and try again. Your phone's clock must be on automatic time."
        else:
            plain, hashed = _new_recovery_codes()
            with transaction.atomic():
                device.confirmed_at = timezone.now()
                device.recovery_hashes = hashed
                device.last_step = step
                device.save()
            _accept(request, device)
            return render(request, "accounts/mfa_codes.html", {"codes": plain, "next": nxt})
    return render(request, "accounts/mfa_setup.html", {
        "secret": totp.grouped(device.secret), "uri": totp.uri(device.secret, _account(request.user)),
        "account": _account(request.user), "next": nxt, "error": error})


@never_cache
@require_http_methods(["GET", "POST"])
def verify(request):
    if not request.user.is_authenticated or not request.user.is_staff:
        return redirect("/admin/login/?next=/admin/")
    nxt = _safe_next(request, request.GET.get("next") or request.POST.get("next"))
    device = _device(request.user)
    if device is None or not device.is_active:
        return redirect(f"{reverse('accounts_mfa_setup')}?{urlencode({'next': nxt})}")
    if request.session.get(SESSION_KEY):
        return HttpResponseRedirect(nxt)
    error = ""
    if request.method == "POST":
        if not allow("mfa", str(request.user.pk), 8, 600):
            return too_many(request)
        raw = (request.POST.get("code") or "").strip()
        step = totp.verify(device.secret, raw, device.last_step)
        if step is not None:
            _accept(request, device, step)
            return HttpResponseRedirect(nxt)
        used = _use_recovery_code(device, raw)
        if used:
            _accept(request, device)
            left = len(device.recovery_hashes)
            messages.warning(request, f"You signed in with a recovery code. {left} left. Set up your app again soon if you lost your phone.")
            return HttpResponseRedirect(nxt)
        error = "That code is not right. Use the 6-digit number from your app, or one of your recovery codes."
    return render(request, "accounts/mfa_verify.html", {"next": nxt, "error": error, "account": _account(request.user)})


def _use_recovery_code(device, raw):
    cleaned = raw.replace(" ", "").upper()
    if len(cleaned) == 8 and "-" not in cleaned:
        cleaned = f"{cleaned[:4]}-{cleaned[4:]}"
    if len(cleaned) != 9:
        return False
    for hashed in list(device.recovery_hashes):
        if check_password(cleaned, hashed):
            device.recovery_hashes = [h for h in device.recovery_hashes if h != hashed]
            device.save(update_fields=["recovery_hashes"])
            return True
    return False


def reset_for(user):
    """Remove someone's two-step sign-in so they set it up again at their next admin visit. Returns True if one existed."""
    deleted, _ = AdminMFA.objects.filter(user=user).delete()
    return bool(deleted)


urlpatterns = [
    path("setup/", setup, name="accounts_mfa_setup"),
    path("verify/", verify, name="accounts_mfa_verify"),
]
