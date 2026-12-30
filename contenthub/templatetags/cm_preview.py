"""Small helpers so the Content Manager can show what a record contains: its picture, its attachment and its type."""
import os

from django import template

register = template.Library()
IMAGE_EXT = ('.jpg', '.jpeg', '.png', '.gif', '.webp', '.bmp')


def _file_info(f):
    try:
        url = f.url
    except Exception:
        return None
    name = os.path.basename(getattr(f, 'name', '') or '')
    ext = os.path.splitext(name)[1].lower()
    return {'url': url, 'name': name, 'ext': ext.lstrip('.').upper() or 'FILE', 'is_image': ext in IMAGE_EXT, 'is_pdf': ext == '.pdf'}


@register.filter
def preview(record):
    """{'image': url or '', 'files': [..], 'link': url} for whatever the record holds (picture, attachment, document, link)."""
    out = {'image': '', 'files': [], 'link': ''}
    if record is None:
        return out
    for field in ('image', 'photo', 'cover_image'):
        f = getattr(record, field, None)
        if f:
            info = _file_info(f)
            if info and not out['image']:
                out['image'] = info['url']
    for field in ('attachment', 'file', 'introduction_document'):
        f = getattr(record, field, None)
        if f:
            info = _file_info(f)
            if not info:
                continue
            if info['is_image'] and not out['image']:
                out['image'] = info['url']
            else:
                out['files'].append(info)
    out['link'] = getattr(record, 'external_url', '') or ''
    return out


@register.filter
def type_label(record):
    """The kind of content: News, Photo, Policy, Poll ... (empty for sections that have no kinds)."""
    from contenthub.manager_views import TYPE_LABELS
    for field in ('category', 'kind'):
        value = getattr(record, field, None)
        if value and hasattr(record, 'get_%s_display' % field):
            return TYPE_LABELS.get(value) or getattr(record, 'get_%s_display' % field)()
    return ''


@register.filter
def type_key(record):
    return getattr(record, 'category', '') or getattr(record, 'kind', '') or ''


IMAGE_HINTS = {
    ('announcements', 'image'): 'Best size 1600 × 1200 px (landscape, 4:3). Shown in 4:3 on the home page and cropped to fit news cards. Smallest useful size 1200 × 900.',
    ('resources', 'cover_image'): 'Best size 1200 × 675 px (landscape, 16:9). Cards show a wide banner, so keep the important part in the middle.',
    ('joiners', 'photo'): 'Best size 600 × 600 px (square), face in the centre. It is shown in a round frame.',
    ('events', 'image'): 'Best size 1600 × 900 px (landscape, 16:9).',
    ('activities', 'image'): 'Best size 1600 × 900 px (landscape, 16:9).',
}


@register.filter
def image_hint(slug, field_name):
    """Recommended picture size for an upload field (pictures fit automatically; this is the size that looks best)."""
    return IMAGE_HINTS.get((slug, field_name), 'Best size 1600 × 1200 px. The picture is fitted automatically on every device.' if field_name in ('image', 'photo', 'cover_image') else '')
