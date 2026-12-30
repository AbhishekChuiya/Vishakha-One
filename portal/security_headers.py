"""Browser security headers and "no caching of signed-in pages" (VAPT WAPT-05 and WAPT-08).

* Signed-in pages are sent with `Cache-Control: no-store`, so the Back button after sign-out shows nothing from the cache.
* Every response gets nosniff, a referrer policy, a permissions policy (the microphone stays allowed for voice search) and a
  Content-Security-Policy. The CSP allows only this site (plus https images/video/frames, which editors embed) and no plugins.
  VONE_CSP_MODE: enforce (default) | report-only | off.   VONE_CSP_EXTRA_FRAME / _IMG: extra hosts if ever needed.
* HSTS is a Django setting (VONE_HSTS_SECONDS, off by default): it applies to the whole host name on every port, so turn it on
  only when nothing else on that host name needs plain http.
"""
import os

from django.utils.cache import add_never_cache_headers, patch_vary_headers

PERMISSIONS = "camera=(), microphone=(self), geolocation=(), payment=(), usb=(), accelerometer=(), gyroscope=(), magnetometer=(), interest-cohort=()"


def _csp():
    extra_frame = os.getenv("VONE_CSP_EXTRA_FRAME", "").strip()
    extra_img = os.getenv("VONE_CSP_EXTRA_IMG", "").strip()
    return "; ".join([
        "default-src 'self'",
        "script-src 'self' 'unsafe-inline' 'wasm-unsafe-eval'",
        "style-src 'self' 'unsafe-inline'",
        f"img-src 'self' data: blob: https: {extra_img}".strip(),
        f"media-src 'self' blob: https: {extra_img}".strip(),
        "font-src 'self' data:",
        "connect-src 'self'",
        f"frame-src 'self' https: {extra_frame}".strip(),
        "worker-src 'self'",
        "manifest-src 'self'",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'self'",
    ])


class SecurityHeadersMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response
        self.mode = os.getenv("VONE_CSP_MODE", "enforce").strip().lower()
        self.csp = _csp()

    def __call__(self, request):
        response = self.get_response(request)
        h = response
        h.setdefault("X-Content-Type-Options", "nosniff")
        h.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        h.setdefault("Permissions-Policy", PERMISSIONS)
        h.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        if self.mode != "off" and "Content-Security-Policy" not in h and "Content-Security-Policy-Report-Only" not in h:
            h["Content-Security-Policy-Report-Only" if self.mode == "report-only" else "Content-Security-Policy"] = self.csp
        path = request.path
        user = getattr(request, "user", None)
        if not path.startswith(("/static/", "/media/")) and "Cache-Control" not in h:
            html = "text/html" in (h.get("Content-Type") or "")
            if html or (user is not None and user.is_authenticated):
                add_never_cache_headers(h)
                patch_vary_headers(h, ("Cookie",))
        return response
