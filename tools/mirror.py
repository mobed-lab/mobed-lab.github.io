"""Mirror the public part of mobed.yonsei.ac.kr into a static GitHub Pages site.

Usage: python -I mirror.py <out_dir>
"""
import os, re, sys, time, html, urllib.parse, urllib.request, ssl
from collections import deque

BASE = "https://mobed.yonsei.ac.kr/"
HOST = "mobed.yonsei.ac.kr"
OUT = sys.argv[1]
EXCLUDE_MIDS = {"lab_board"}           # lab-only board
ctx = ssl.create_default_context()
UA = {"User-Agent": "Mozilla/5.0 (static-mirror)"}

page_queue = deque()
page_seen = {}          # mid(lower) -> canonical mid
asset_queue = deque()
asset_seen = {}         # absolute url -> local path
failed = []


def fetch(url):
    for attempt in range(3):
        try:
            p = urllib.parse.urlsplit(url)
            url = urllib.parse.urlunsplit(p._replace(path=urllib.parse.quote(urllib.parse.unquote(p.path))))
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, context=ctx, timeout=60) as r:
                return r.read(), r.headers
        except Exception as e:
            err = e
            time.sleep(1)
    failed.append((url, str(err)))
    return None, None


def page_file(mid):
    return "index.html" if mid.lower() == "homepage" else f"{mid}.html"


def is_internal(u):
    p = urllib.parse.urlparse(u)
    return p.scheme in ("http", "https", "") and (p.netloc in ("", HOST, "www." + HOST))


def asset_local(absurl):
    """Map an internal asset URL to a local path (relative to site root)."""
    if absurl in asset_seen:
        return asset_seen[absurl]
    p = urllib.parse.urlparse(absurl)
    path = urllib.parse.unquote(p.path).lstrip("/")
    q = urllib.parse.parse_qs(p.query)
    if path.endswith("mobed_pages/pdf/index.php") and "name" in q:
        path = f"mobed_pages/pdf/{q['name'][0]}.pdf"
    asset_seen[absurl] = path
    asset_queue.append(absurl)
    return path


def rel(from_file, to_path):
    d = os.path.dirname(from_file)
    r = os.path.relpath(to_path, d or ".").replace("\\", "/")
    return urllib.parse.quote(r, safe="/#?=&.-_~%")


def resolve_link(raw, base_url, from_file, kind):
    """Return the rewritten link, or None to leave it untouched."""
    val = html.unescape(raw.strip()).strip("\"' ")
    if not val or val.startswith(("#", "mailto:", "javascript:", "data:", "tel:")):
        return None
    # broken authoring artifacts seen on the live site
    m = re.search(r"index\.php\?mid=([A-Za-z0-9_]+)", val, re.I)
    if "file:///" in val and m:
        val = "/index.php?mid=" + m.group(1)
    absu = urllib.parse.urljoin(base_url, val)
    if not is_internal(absu):
        return None
    p = urllib.parse.urlparse(absu)
    q = urllib.parse.parse_qs(p.query)
    frag = ("#" + p.fragment) if p.fragment else ""
    if p.path in ("", "/", "/index.php"):
        if "act" in q:                       # login / signup etc. -> drop
            return "#"
        mid = q.get("mid", ["Homepage"])[0]
        if mid.lower() in EXCLUDE_MIDS:
            return "#"
        if "document_srl" in q:
            return None
        key = mid.lower()
        if key not in page_seen:
            page_seen[key] = mid
            page_queue.append(mid)
        return rel(from_file, page_file(page_seen[key])) + frag
    if p.path.endswith(".html") and "mobed_pages" in p.path and kind == "a":
        # e.g. /mobed_pages/Publication.html# -> same-page anchor
        return "#" + p.fragment
    return rel(from_file, asset_local(absu))


ATTR_RE = re.compile(r'''(?P<pre>(?<![.\w])(?P<attr>href|src|background|action)\s*=\s*)(?:(?P<q>["'])(?P<val>.*?)(?P=q)|(?P<val2>[^\s>"']+))''', re.I | re.S)
JS_SRC_RE = re.compile(r'''(\.src\s*=\s*)(["'])([^"']+)\2''')
CSS_URL_RE = re.compile(r'''url\(\s*(["']?)([^"')]+)\1\s*\)''', re.I)
CSS_IMPORT_RE = re.compile(r'''@import\s+(["'])([^"']+)\1''', re.I)


def rewrite_html(text, base_url, from_file):
    def attr_sub(m):
        kind = "a" if m.group("attr").lower() in ("href", "action") else "res"
        val = m.group("val") if m.group("q") else m.group("val2")
        new = resolve_link(val, base_url, from_file, kind)
        if new is None:
            return m.group(0)
        q = m.group("q") or '"'
        return f"{m.group('pre')}{q}{new}{q}"
    text = ATTR_RE.sub(attr_sub, text)

    def js_sub(m):
        new = resolve_link(m.group(3), base_url, from_file, "res")
        return m.group(0) if new is None else f"{m.group(1)}{m.group(2)}{new}{m.group(2)}"
    text = JS_SRC_RE.sub(js_sub, text)

    def css_sub(m):
        new = resolve_link(m.group(2), base_url, from_file, "res")
        return m.group(0) if new is None else f"url({m.group(1)}{new}{m.group(1)})"
    text = CSS_URL_RE.sub(css_sub, text)
    # XE runtime variables pointing at the old host
    text = text.replace('var enforce_ssl = true;', 'var enforce_ssl = false;')
    text = re.sub(r'(var (?:current_url|request_uri|default_url) = )"https://mobed\.yonsei\.ac\.kr/[^"]*"',
                  r'\1"./"', text)
    # canonical / og / rss pointing to the old site
    text = re.sub(r'<link rel="canonical"[^>]*>\s*', '', text)
    text = re.sub(r'<meta property="og:url"[^>]*>\s*', '', text)
    text = re.sub(r'<link rel="alternate" type="application/(?:rss|atom)\+xml"[^>]*/>', '', text)
    return text


def rewrite_css(text, base_url, from_file):
    def css_sub(m):
        new = resolve_link(m.group(2), base_url, from_file, "res")
        return m.group(0) if new is None else f"url({m.group(1)}{new}{m.group(1)})"
    text = CSS_URL_RE.sub(css_sub, text)

    def imp_sub(m):
        new = resolve_link(m.group(2), base_url, from_file, "res")
        return m.group(0) if new is None else f"@import {m.group(1)}{new}{m.group(1)}"
    return CSS_IMPORT_RE.sub(imp_sub, text)


def save(path, data):
    full = os.path.join(OUT, path)
    os.makedirs(os.path.dirname(full) or OUT, exist_ok=True)
    with open(full, "wb") as f:
        f.write(data)


def decode(data, headers):
    cs = (headers.get_content_charset() if headers else None) or "utf-8"
    try:
        return data.decode(cs), cs
    except UnicodeDecodeError:
        return data.decode("cp949", errors="replace"), "cp949"


def main():
    for mid in ["Homepage", "Research", "Publication", "People", "Contact_us"]:
        page_seen[mid.lower()] = mid
        page_queue.append(mid)
    while page_queue or asset_queue:
        while page_queue:
            mid = page_queue.popleft()
            url = f"{BASE}index.php?mid={mid}"
            data, hd = fetch(url)
            if data is None:
                continue
            text, cs = decode(data, hd)
            if "요청한 기능을 실행할 수 있는 권한이 없습니다" in text:
                print("SKIP (restricted):", mid)
                continue
            out = page_file(mid)
            text = rewrite_html(text, url, out)
            if mid.lower() == "publication_past":   # source file is missing on the live site; use the recovered copy
                src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "publication_past_content.html")
                with open(src, encoding="utf-8") as f:
                    text = text.replace('<div class="content"></div>', '<div class="content">' + f.read().strip() + "</div>")
            save(out, text.encode(cs))
            print("PAGE", mid, "->", out)
        while asset_queue:
            u = asset_queue.popleft()
            local = asset_seen[u]
            data, hd = fetch(u)
            if data is None:
                print("FAIL", u)
                continue
            if local.endswith(".css"):
                text, cs = decode(data, hd)
                data = rewrite_css(text, u, local).encode(cs)
            save(local, data)
            print("ASSET", local, len(data))
    save(".nojekyll", b"")
    print("\nFAILED:", len(failed))
    for u, e in failed:
        print("  ", u, e)


if __name__ == "__main__":
    main()
