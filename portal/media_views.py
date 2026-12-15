"""Uploaded files (photos, documents, videos) are served only to signed-in people (VAPT WAPT-01).

nginx must NOT serve /media/ itself. Two ways to deliver the bytes:
  * VONE_MEDIA_ACCEL=/protected-media/   (recommended) Django checks the login, then asks nginx to send the file
    through an `internal` location: fast and supports video seeking.
  * unset: Django streams the file itself (works with no nginx change, fine for this size).
Feedback screenshots are never served here; only the Content Manager feedback view can show them.
"""
import mimetypes
import os
import re

from django.conf import settings
from django.http import FileResponse, Http404, HttpResponse, HttpResponseNotModified
from django.utils._os import safe_join
from django.utils.http import http_date
from django.views.decorators.http import require_GET

PRIVATE_PREFIXES = ("feedback/",)
INLINE_TYPES = ("image/png", "image/jpeg", "image/webp", "image/gif", "image/x-icon", "application/pdf")
INLINE_GROUPS = ("video/", "audio/")
RANGE = re.compile(r"bytes=(\d*)-(\d*)$")


def _inline(ctype):
    return ctype in INLINE_TYPES or ctype.startswith(INLINE_GROUPS)


def _chunks(path, start, length, size=64 * 1024):
    with open(path, "rb") as fh:
        fh.seek(start)
        left = length
        while left > 0:
            data = fh.read(min(size, left))
            if not data:
                break
            left -= len(data)
            yield data


@require_GET
def serve(request, path):
    user = request.user
    if not user.is_authenticated or not user.is_active:
        return HttpResponse(status=401)
    clean = (path or "").replace("\\", "/").lstrip("/")
    if not clean or clean.startswith(PRIVATE_PREFIXES) or ".." in clean.split("/"):
        raise Http404()
    try:
        full = safe_join(settings.MEDIA_ROOT, clean)
    except Exception:
        raise Http404()
    if not os.path.isfile(full):
        raise Http404()
    ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
    accel = os.getenv("VONE_MEDIA_ACCEL", "").strip()
    stat = os.stat(full)
    size = stat.st_size
    if accel:
        resp = HttpResponse(status=200)
        resp["X-Accel-Redirect"] = accel.rstrip("/") + "/" + clean
        resp["Content-Type"] = ctype
    else:
        rng = RANGE.match(request.headers.get("Range", "").strip())
        if rng and (rng.group(1) or rng.group(2)):
            start = int(rng.group(1)) if rng.group(1) else max(0, size - int(rng.group(2)))
            end = int(rng.group(2)) if rng.group(1) and rng.group(2) else size - 1
            end = min(end, size - 1)
            if start > end or start >= size:
                resp = HttpResponse(status=416)
                resp["Content-Range"] = f"bytes */{size}"
                return resp
            resp = FileResponse(_chunks(full, start, end - start + 1), status=206, content_type=ctype)
            resp["Content-Range"] = f"bytes {start}-{end}/{size}"
            resp["Content-Length"] = str(end - start + 1)
        else:
            resp = FileResponse(open(full, "rb"), content_type=ctype)
            resp["Content-Length"] = str(size)
        resp["Accept-Ranges"] = "bytes"
    name = os.path.basename(full).replace('"', "")
    resp["Content-Disposition"] = f'{"inline" if _inline(ctype) else "attachment"}; filename="{name}"'
    resp["X-Content-Type-Options"] = "nosniff"
    resp["Content-Security-Policy"] = "sandbox; default-src 'none'; img-src 'self' data:; media-src 'self'; style-src 'unsafe-inline'"
    resp["Cache-Control"] = "private, max-age=3600"
    resp["Last-Modified"] = http_date(stat.st_mtime)
    return resp
