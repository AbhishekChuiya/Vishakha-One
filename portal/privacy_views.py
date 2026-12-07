"""Privacy notice page and the one-time consent screen."""
from django.shortcuts import redirect, render
from django.utils import translation
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache

from .models import ConsentRecord, PrivacyNotice
from .views import context


def _notice_text(notice):
    return notice.body_hi if translation.get_language() == "hi" and notice.body_hi.strip() else notice.body


@never_cache
def privacy(request):
    notice = PrivacyNotice.current()
    accepted = ConsentRecord.objects.filter(user=request.user, version=notice.version).first()
    data = context()
    data.update(section="privacy", heading="Privacy notice", notice=notice, text=_notice_text(notice), accepted=accepted)
    return render(request, "portal/privacy.html", data)


@never_cache
def consent(request):
    notice = PrivacyNotice.current()
    nxt = request.POST.get("next") or request.GET.get("next") or "/"
    if not url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}) or nxt.startswith("/consent"):
        nxt = "/"
    if ConsentRecord.objects.filter(user=request.user, version=notice.version).exists():
        return redirect(nxt)
    error = ""
    if request.method == "POST":
        if request.POST.get("agree") == "on":
            ConsentRecord.objects.get_or_create(user=request.user, version=notice.version, defaults={"language": (translation.get_language() or "")[:5]})
            return redirect(nxt)
        error = "Please tick the box to confirm you have read the notice."
    data = context()
    data.update(section="privacy", heading="Privacy notice", notice=notice, text=_notice_text(notice), next=nxt, error=error)
    return render(request, "portal/consent.html", data)
