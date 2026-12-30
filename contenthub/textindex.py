"""Pull plain text out of an uploaded document so that search can look inside it.
Everything here is best effort: a file that cannot be read simply has no searchable text."""
import logging
import re
import zipfile

LIMIT = 200_000
logging.getLogger('pypdf').setLevel(logging.CRITICAL)


def _pdf(f):
    try:
        from pypdf import PdfReader
    except Exception:          # pypdf not installed: documents are still found by title and summary
        return ''
    reader = PdfReader(f)
    out = []
    for page in reader.pages[:200]:
        out.append(page.extract_text() or '')
        if sum(map(len, out)) > LIMIT:
            break
    return '\n'.join(out)


def _office(f, parts):
    with zipfile.ZipFile(f) as z:
        names = sorted(n for n in z.namelist() if any(n.startswith(p) for p in parts) and n.endswith('.xml'))
        text = ' '.join(re.sub(r'<[^>]+>', ' ', z.read(n).decode('utf8', 'ignore')) for n in names[:200])
    return text


def extract_text(fieldfile):
    name = (fieldfile.name or '').lower()
    opened = False
    try:
        if fieldfile.closed:
            fieldfile.open('rb')
            opened = True
        fieldfile.seek(0)
        try:
            if name.endswith('.pdf'):
                text = _pdf(fieldfile)
            elif name.endswith('.docx'):
                text = _office(fieldfile, ('word/document',))
            elif name.endswith('.pptx'):
                text = _office(fieldfile, ('ppt/slides/slide',))
            elif name.endswith('.xlsx'):
                text = _office(fieldfile, ('xl/sharedStrings',))
            else:
                text = ''
        finally:
            try:
                fieldfile.seek(0)         # leave a new upload ready to be saved
            except Exception:
                pass
            if opened:
                fieldfile.close()
    except Exception:
        return ''
    return re.sub(r'\s+', ' ', text).strip()[:LIMIT]
