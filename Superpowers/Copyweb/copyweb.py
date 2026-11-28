"""Copy a website exactly: its own HTML, CSS, JS, fonts, images and animations, saved so it runs offline.

    python copyweb.py URL [--out DIR] [--pages 1] [--width 1440] [--max-mb 400]
    python copyweb.py --serve DIR [--port 8790]          # open the copy at http://localhost:8790/
    python copyweb.py --compare DIR [--port 8790]        # screenshot original and copy, write compare.png + score

How: the installed Chrome (through Playwright) opens the page, scrolls it top to bottom so lazy images, fonts and
scroll animations load, and every response that comes back (HTML, CSS, JS chunks, fonts, images, video, JSON) is
written to DIR/site/<host>/<path>. Links to other hosts inside HTML, CSS and JS text are pointed at /_ext/<host>/...
The bundled server serves that tree the way the real site did (same paths, same query strings, right types), so
the site's own JS runs unchanged and the copy behaves like the original. DIR/snapshot.html is also written: the
finished page as the browser drew it, scripts removed, for sites whose JS will not run from a copy.
"""
import argparse
import hashlib
import http.server
import json
import mimetypes
import os
import re
import socketserver
import sys
import threading
import time
from urllib.parse import urljoin, urlsplit

SKIP_SCHEMES = ("data:", "blob:", "chrome-extension:", "about:")
TEXT_TYPES = ("text/", "javascript", "json", "xml", "svg", "manifest")


def qhash(query):
    return "" if not query else "__q" + hashlib.sha1(query.encode()).hexdigest()[:10]


def local_path(root, url, is_html=False):
    """Where a URL lives in the copy: site/<host>/<path>, folders get index.html, queries get a short hash."""
    u = urlsplit(url)
    path = u.path or "/"
    if path.endswith("/"):
        path += "index.html"
    elif is_html and not os.path.splitext(path)[1]:
        path += "/index.html"
    name = path.lstrip("/")
    if u.query and not is_html:
        base, ext = os.path.splitext(name)
        name = base + qhash(u.query) + ext
    safe = re.sub(r'[<>:"|?*]', "_", name)
    return os.path.join(root, "site", u.netloc.replace(":", "_"), *safe.split("/"))


def scroll_through(page):
    """Scroll down slowly and back, so lazy images, fonts and scroll animations all load."""
    height = page.evaluate("document.documentElement.scrollHeight")
    y = 0
    while y < height:
        y += 700
        page.mouse.wheel(0, 700)
        page.wait_for_timeout(250)
        height = page.evaluate("document.documentElement.scrollHeight")
    page.wait_for_timeout(1200)
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(800)


ASSET_EXT = r"(?:mp3|wav|ogg|m4a|aac|flac|mp4|webm|mov|m3u8|png|jpe?g|gif|webp|avif|svg|ico|woff2?|ttf|otf|eot|json|lottie|glb|gltf|riv|css|js)"

# Every URL the page could need, not only what loaded: <audio>/<video> that wait for a click, srcset sizes,
# hover-only backgrounds and fonts in CSS rules, and file paths written inside scripts.
REFERENCED_JS = r"""(ext) => {
  const out = new Set(), add = u => { try { if (u && !/^(data|blob|javascript|mailto|tel):/i.test(u)) out.add(new URL(u, location.href).href); } catch {} };
  document.querySelectorAll('[src],[poster],[data-src],[data-bg],[data-background]').forEach(e => ['src','poster','data-src','data-bg','data-background'].forEach(a => add(e.getAttribute(a))));
  document.querySelectorAll('[srcset],[data-srcset]').forEach(e => (e.getAttribute('srcset') || e.getAttribute('data-srcset') || '').split(',').forEach(p => add(p.trim().split(/\s+/)[0])));
  document.querySelectorAll('link[href]').forEach(e => { if (!/^(canonical|alternate|dns-prefetch|preconnect)$/i.test(e.rel)) add(e.href); });
  const fileRe = new RegExp('\\.' + ext + '(\\?|$)', 'i');
  document.querySelectorAll('a[href]').forEach(e => { if (fileRe.test(e.href)) add(e.href); });
  const urlRe = /url\(\s*['"]?([^'")]+)['"]?\s*\)/g;
  document.querySelectorAll('[style]').forEach(e => { for (const m of e.getAttribute('style').matchAll(urlRe)) add(m[1]); });
  for (const sh of document.styleSheets) {
    try { const base = sh.href || location.href; for (const r of sh.cssRules) for (const m of r.cssText.matchAll(urlRe)) { try { out.add(new URL(m[1], base).href); } catch {} } } catch {}
  }
  const strRe = new RegExp('["\'`]([^"\'`\\s]+\\.' + ext + '(?:\\?[^"\'`\\s]*)?)["\'`]', 'gi');
  document.querySelectorAll('script:not([src])').forEach(s => { for (const m of s.textContent.matchAll(strRe)) add(m[1]); });
  return [...out].filter(u => /^https?:/.test(u));
}"""


def sweep(page, ctx, keep, saved):
    """Hover what can be hovered (hover images, menus and JS that loads on hover), then fetch every referenced
    file that did not load by itself: sounds, videos waiting for a click, other srcset sizes, hover backgrounds."""
    try:
        points = page.evaluate("""() => [...new Set([...document.querySelectorAll('a, button, [role=button], [onclick], summary, label, [tabindex]')]
            .concat([...document.querySelectorAll('body *')].filter(e => getComputedStyle(e).cursor === 'pointer')))]
            .map(e => e.getBoundingClientRect()).filter(r => r.width > 4 && r.height > 4)
            .slice(0, 80).map(r => [r.left + r.width / 2, r.top + r.height / 2 + scrollY])""")
        for x, y in points:
            top = max(0, y - 300)
            page.evaluate(f"window.scrollTo(0, {top})")
            page.mouse.move(x, y - page.evaluate("scrollY"))
            page.wait_for_timeout(60)
        page.mouse.move(1, 1)
        page.evaluate("window.scrollTo(0, 0)")
    except Exception:
        pass
    try:
        urls = page.evaluate(REFERENCED_JS, ASSET_EXT)
    except Exception:
        urls = []
    got = 0
    for u in urls:
        if u in saved:
            continue
        try:
            r = ctx.request.get(u, headers={"Referer": page.url}, timeout=30000)
            if r.ok:
                keep(u, r.status, r.headers.get("content-type", ""), r.body())
                got += 1
        except Exception:
            pass
    if got:
        print(f"  +{got} referenced files that had not loaded (sounds, hover images, other sizes)", flush=True)


def css_blocks(text):
    """(at-rules around it, selector, body) for every rule at any depth, plus @keyframes blocks."""
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    out, stack, start = [], [], 0
    for i, ch in enumerate(text):
        if ch == "{":
            stack.append((text[start:i].strip(), i + 1))
            start = i + 1
        elif ch == "}":
            if stack:
                sel, b = stack.pop()
                body = text[b:i]
                if sel.startswith(("@keyframes", "@-webkit-keyframes")):
                    out.append(("", sel, ""))
                elif "{" not in body and not any(x[0].startswith(("@keyframes", "@-webkit-keyframes")) for x in stack):
                    out.append((" ".join(x[0] for x in stack if x[0].startswith("@")), sel, body.strip()))
            start = i + 1
    return out


def interactions(out, saved, html_texts):
    """interactions.md: everything the site does when touched, so a copy or a redesign keeps all of it."""
    css_texts, js_texts = [], []
    for path in saved.values():
        low = path.lower()
        try:
            if low.endswith(".css"):
                css_texts.append(open(path, encoding="utf-8", errors="ignore").read())
            elif low.endswith((".js", ".mjs")):
                js_texts.append(open(path, encoding="utf-8", errors="ignore").read())
        except OSError:
            pass
    for h in html_texts:
        css_texts += re.findall(r"<style[^>]*>(.*?)</style>", h, flags=re.S | re.I)
        js_texts += re.findall(r"<script(?![^>]*\ssrc=)[^>]*>(.*?)</script>", h, flags=re.S | re.I)
    states, keyframes, transitions, animations = [], [], set(), set()
    flat = lambda t: re.sub(r"\s+", " ", t)
    for t in css_texts:
        for at, sel, body in css_blocks(t):
            if sel.startswith(("@keyframes", "@-webkit-keyframes")):
                keyframes.append(sel.split(None, 1)[-1])
                continue
            if re.search(r":(hover|active|focus|focus-visible|focus-within|checked|target)\b|:has\(", sel):
                where = f" ({at})" if at else ""
                states.append(f"- `{flat(sel)[:140]}`{where}: {flat(body)[:220]}")
            for m in re.finditer(r"(?:^|;)\s*transition\s*:\s*([^;]+)", body):
                transitions.add(f"`{flat(sel)[:70]}`: {m.group(1).strip()[:110]}")
            for m in re.finditer(r"(?:^|;)\s*animation(?:-name)?\s*:\s*([^;]+)", body):
                animations.add(f"`{flat(sel)[:70]}`: {m.group(1).strip()[:110]}")
    js = "\n".join(js_texts)
    events = {}
    for m in re.finditer(r"addEventListener\(\s*['\"]([\w:-]+)['\"]", js):
        events[m.group(1)] = events.get(m.group(1), 0) + 1
    for m in re.finditer(r"\bon(click|mouse\w+|pointer\w+|touch\w+|key\w+|scroll|wheel|resize)\s*=", js):
        events[m.group(1)] = events.get(m.group(1), 0) + 1
    sounds = sorted({os.path.basename(urlsplit(u).path) for u in saved if re.search(r"\.(mp3|wav|ogg|m4a|aac)(\?|$)", u, re.I)})
    libs = [n for n, pat in [("GSAP", r"\bgsap\b|ScrollTrigger"), ("Lenis smooth scroll", r"\bLenis\b"), ("Locomotive Scroll", r"LocomotiveScroll"),
            ("Three.js", r"WebGLRenderer"), ("Lottie", r"lottie|bodymovin"), ("Swiper", r"\bSwiper\b"), ("Framer Motion", r"framer-motion"),
            ("Rive", r"@rive-app|new Rive\("), ("Splide", r"\bSplide\b"), ("AOS", r"\bAOS\.init")] if re.search(pat, js)]
    hints = [h for h, pat in [("mouse parallax or tilt: mousemove moves things", r"mousemove[\s\S]{0,1500}?(transform|translate|rotate|setProperty)"),
             ("sound plays on click or on entering", r"\.play\(\)"), ("copy to clipboard", r"clipboard\.writeText"),
             ("reveals on scroll (IntersectionObserver)", r"IntersectionObserver"), ("requestAnimationFrame loop", r"requestAnimationFrame"),
             ("custom cursor", r"cursor[\s\S]{0,200}?(mousemove|pointermove)"), ("splash or gate before the page", r"splash|intro|preloader|gate"),
             ("text typing or scramble", r"setInterval[\s\S]{0,300}?(textContent|innerText)")] if re.search(pat, js, re.I)]
    lines = ["# interactions", "", "What the site does when touched. A copy keeps all of it; a redesign keeps every item, adapted to the new look.", ""]
    lines += ["## sounds"] + ([f"- {x}" for x in sounds] or ["- none found"])
    if hints:
        lines += ["", "## behaviour in scripts"] + [f"- {x}" for x in hints]
    if libs:
        lines += ["", "## libraries"] + [f"- {x}" for x in libs]
    if events:
        lines += ["", "## js events", "- " + ", ".join(f"{k} ({v})" for k, v in sorted(events.items(), key=lambda kv: -kv[1])[:30])]
    lines += ["", f"## hover, press and focus states ({len(states)})"] + states[:150]
    if keyframes:
        lines += ["", f"## keyframes ({len(set(keyframes))})", "- " + ", ".join(dict.fromkeys(keyframes))]
    if animations:
        lines += ["", f"## animations in use ({len(animations)})"] + [f"- {x}" for x in sorted(animations)[:60]]
    if transitions:
        lines += ["", f"## transitions ({len(transitions)})"] + [f"- {x}" for x in sorted(transitions)[:80]]
    with open(os.path.join(out, "interactions.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    print(f"interactions.md: {len(states)} hover/press states, {len(set(keyframes))} keyframes, {len(transitions)} transitions, "
          f"{len(sounds)} sounds, {len(events)} event types")


def rewrite_url(u, main):
    """The path the copy will see for a URL: the main host's become root paths, others /_ext/<host>/..."""
    p = urlsplit(u)
    path = p.path + (("?" + p.query) if p.query else "")
    return path if p.netloc == main else f"/_ext/{p.netloc.replace(':', '_')}{path}"


def capture(url, out, pages, width, max_bytes, extra_widths=(1024, 768, 390)):
    from playwright.sync_api import sync_playwright

    main = urlsplit(url).netloc
    saved, types, total = {}, {}, [0]
    api = {}                                            # "METHOD url#bodyhash" -> {file, type, status}
    os.makedirs(out, exist_ok=True)

    def keep_api(method, req_url, body_in, status, ctype, body):
        key = f"{method} {req_url}#{hashlib.sha1(body_in or b'').hexdigest()[:10]}"
        if key in api or total[0] + len(body) > max_bytes:
            return
        name = hashlib.sha1(key.encode()).hexdigest()[:16]
        os.makedirs(os.path.join(out, "site", "_api"), exist_ok=True)
        with open(os.path.join(out, "site", "_api", name), "wb") as fh:
            fh.write(body)
        api[key] = {"file": name, "type": ctype.split(";")[0].strip(), "status": status}
        total[0] += len(body)

    def keep(resp_url, status, ctype, body):
        if resp_url.startswith(SKIP_SCHEMES) or status >= 400 or resp_url in saved:
            return
        if total[0] + len(body) > max_bytes:
            return
        is_html = "text/html" in ctype
        path = local_path(out, resp_url, is_html)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as fh:
            fh.write(body)
        saved[resp_url] = path
        types[os.path.relpath(path, os.path.join(out, "site")).replace("\\", "/")] = ctype.split(";")[0].strip()
        total[0] += len(body)

    def on_route(route):
        req = route.request
        if req.url.startswith(SKIP_SCHEMES):
            return route.continue_()
        try:
            resp = route.fetch()
            body = resp.body()
            if req.method == "GET":
                keep(req.url, resp.status, resp.headers.get("content-type", ""), body)
            elif req.method in ("POST", "PUT", "PATCH") and resp.status < 400:
                keep_api(req.method, rewrite_url(req.url, main), req.post_data_buffer, resp.status, resp.headers.get("content-type", ""), body)
            route.fulfill(response=resp, body=body)
        except Exception:
            try:
                route.continue_()
            except Exception:
                pass

    queue, seen, shots, html_texts = [url], set(), [], []
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        ctx = browser.new_context(viewport={"width": width, "height": 900}, service_workers="block",
                                  user_agent=None, locale="en-US")
        ctx.route("**/*", on_route)
        page = ctx.new_page()
        while queue and len(seen) < pages:
            target = queue.pop(0)
            if target in seen:
                continue
            seen.add(target)
            print(f"page {len(seen)}/{pages}: {target}", flush=True)
            try:
                page.goto(target, wait_until="networkidle", timeout=60000)
            except Exception:
                page.wait_for_timeout(3000)
            scroll_through(page)
            sweep(page, ctx, keep, saved)
            try:
                html_texts.append(page.content())
            except Exception:
                pass
            if len(seen) == 1:
                page.screenshot(path=os.path.join(out, "original.png"), full_page=True)
                # the page as drawn: scripts out, links pointed at the copy
                html = page.evaluate("""() => {
                    const d = document.documentElement.cloneNode(true);
                    d.querySelectorAll('script, link[rel=preload][as=script], link[rel=modulepreload]').forEach(e => e.remove());
                    return '<!doctype html>\\n' + d.outerHTML; }""")
                with open(os.path.join(out, "snapshot.html"), "w", encoding="utf-8") as fh:
                    fh.write(html)
            if len(seen) < pages:                       # same-site links for the next pages
                for href in page.eval_on_selector_all("a[href]", "els => els.map(e => e.href)"):
                    h = href.split("#")[0]
                    if urlsplit(h).netloc == main and h not in seen and h not in queue and not h.startswith("mailto:"):
                        queue.append(h)
                # pages reached only from script (a checkout button doing location.href = 'odeme.html')
                code = [html_texts[-1] if html_texts else ""]
                for u, path in list(saved.items()):
                    if urlsplit(u).netloc == main and urlsplit(u).path.endswith(".js") and os.path.exists(path):
                        with open(path, encoding="utf-8", errors="ignore") as fh:
                            code.append(fh.read())
                for m in re.finditer(r"""location(?:\.href)?\s*=\s*['"]([^'"\s]+)['"]|location\.(?:assign|replace)\(\s*['"]([^'"\s]+)['"]""", "\n".join(code)):
                    h = urljoin(page.url, m.group(1) or m.group(2)).split("#")[0]
                    if urlsplit(h).scheme in ("http", "https") and urlsplit(h).netloc == main and h not in seen and h not in queue:
                        queue.append(h)
        # Sites load other images and fonts per screen size (Apple: small/medium/large). Visit every copied page
        # again at tablet and phone widths so the copy also works in a narrower window.
        for w in [x for x in extra_widths if x != width]:
            page.set_viewport_size({"width": w, "height": 900})
            for target in seen:
                print(f"  {w}px: {target}", flush=True)
                try:
                    page.goto(target, wait_until="networkidle", timeout=60000)
                except Exception:
                    page.wait_for_timeout(3000)
                scroll_through(page)
        browser.close()

    interactions(out, saved, html_texts)
    rewrite(out, main, saved)
    with open(os.path.join(out, "types.json"), "w") as fh:
        json.dump({"main": main, "start": urlsplit(url).path or "/", "types": types, "api": api}, fh, indent=1)
    print(f"saved {len(saved)} files, {total[0] / 1e6:.1f} MB, {len(seen)} page(s)")


def rewrite(out, main, saved):
    """Point links at the copy: the main host's absolute URLs become root paths, other hosts go under /_ext/."""
    hosts = {urlsplit(u).netloc for u in saved}
    pairs = []
    for host in sorted(hosts, key=len, reverse=True):
        to = "/" if host == main else f"/_ext/{host.replace(':', '_')}/"
        for scheme in ("https://", "http://", "//"):
            pairs.append((scheme + host + "/", to))
            pairs.append((json.dumps(scheme + host + "/")[1:-1], json.dumps(to)[1:-1]))   # escaped inside JS strings
    for path in list(saved.values()) + [os.path.join(out, "snapshot.html")]:
        if not os.path.exists(path):
            continue
        try:
            with open(path, "rb") as fh:
                raw = fh.read()
            text = raw.decode("utf-8")
        except (UnicodeDecodeError, OSError):
            continue                                    # binary file
        if "\x00" in text[:2000]:
            continue
        new = text
        for a, b in pairs:
            if a in new:
                new = new.replace(a, b)
        new = re.sub(r'\s(integrity|nonce)="[^"]*"', "", new) if path.endswith((".html", "index.html")) else new
        if new != text:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(new)


class CopyHandler(http.server.SimpleHTTPRequestHandler):
    root, main, types, api = "", "", {}, {}

    def log_message(self, *a):
        pass

    def find(self):
        u = urlsplit(self.path)
        parts = u.path.split("/")
        if len(parts) > 2 and parts[1] == "_ext":
            host, rest = parts[2], "/".join(parts[3:])
        else:
            host, rest = self.main.replace(":", "_"), u.path.lstrip("/")
        site = os.path.join(self.root, "site")
        parts_rest = re.sub(r'[<>:"|?*]', "_", rest).split("/")
        # the asked host first, then any other host that served the same path (CDN asset prefixes set at runtime)
        hosts = [host] + [h for h in sorted(os.listdir(site)) if h != host]
        for h in hosts:
            base = os.path.join(site, h, *parts_rest)
            tries = []
            if u.query:
                b, ext = os.path.splitext(base)
                tries.append(b + qhash(u.query) + ext)
            tries += [base, os.path.join(base, "index.html"), base + ".html"]
            for t in tries:
                if os.path.isfile(t):
                    return t
            # same file asked with other query values (image widths and the like): the biggest copy kept
            b, ext = os.path.splitext(base)
            folder = os.path.dirname(b)
            if os.path.isdir(folder):
                stem = os.path.basename(b) + "__q"
                variants = [os.path.join(folder, f) for f in os.listdir(folder) if f.startswith(stem) and f.endswith(ext)]
                if variants:
                    return max(variants, key=os.path.getsize)
                # one size of an image the copy never saw (name_medium.jpg): another size of the same image
                m = re.match(r"(.*[_-])(xsmall|small|medium|large|xlarge)((?:_2x)?\.\w+)$", os.path.basename(base), re.I)
                if m:
                    for size in ("large", "medium", "small", "xlarge", "xsmall"):
                        for retina in ("", "_2x"):
                            alt = os.path.join(folder, m.group(1) + size + retina + m.group(3).replace("_2x", ""))
                            if os.path.isfile(alt):
                                return alt
        return None

    def answer_api(self):
        n = int(self.headers.get("Content-Length") or 0)
        body_in = self.rfile.read(n) if n else b""
        exact = f"{self.command} {self.path}#{hashlib.sha1(body_in).hexdigest()[:10]}"
        hit = self.api.get(exact) or next((v for k, v in self.api.items() if k.startswith(f"{self.command} {self.path}#")), None) \
            or next((v for k, v in self.api.items() if k.split("#")[0].split("?")[0] == f"{self.command} {self.path.split('?')[0]}"), None)
        if not hit:                                     # nothing recorded: an empty success keeps the page's JS going
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            return
        with open(os.path.join(self.root, "site", "_api", hit["file"]), "rb") as fh:
            body = fh.read()
        self.send_response(hit.get("status") or 200)
        self.send_header("Content-Type", hit.get("type") or "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    do_POST = do_PUT = do_PATCH = answer_api

    def do_OPTIONS(self):                               # CORS preflight
        self.send_response(204)
        for h, v in (("Access-Control-Allow-Origin", "*"), ("Access-Control-Allow-Methods", "*"), ("Access-Control-Allow-Headers", "*")):
            self.send_header(h, v)
        self.end_headers()

    def do_GET(self):
        path = self.find()
        if not path:
            # a route the app handles itself: give it the start page, like the real server would
            accept = self.headers.get("Accept", "")
            start = os.path.join(self.root, "site", self.main.replace(":", "_"), "index.html")
            if "text/html" in accept and os.path.isfile(start):
                path = start
            else:
                self.send_error(404)
                return
        rel = os.path.relpath(path, os.path.join(self.root, "site")).replace("\\", "/")
        ctype = self.types.get(rel) or mimetypes.guess_type(path)[0] or "application/octet-stream"
        with open(path, "rb") as fh:
            body = fh.read()
        rng = re.match(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
        if rng and body:                                # video and audio seek with byte ranges
            start = int(rng.group(1) or 0)
            end = min(int(rng.group(2)) if rng.group(2) else len(body) - 1, len(body) - 1)
            part = body[start:end + 1]
            self.send_response(206)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Range", f"bytes {start}-{end}/{len(body)}")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(len(part)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(part)
            return
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


def serve(out, port, background=False):
    with open(os.path.join(out, "types.json")) as fh:
        meta = json.load(fh)
    CopyHandler.root, CopyHandler.main, CopyHandler.types, CopyHandler.api = out, meta["main"], meta["types"], meta.get("api", {})
    # On Windows SO_REUSEADDR lets a second server share a busy port and the old one keeps
    # answering (another copy's page gets compared), so there a busy port moves to the next one.
    socketserver.ThreadingTCPServer.allow_reuse_address = os.name != "nt"
    for p in range(port, port + 30):
        try:
            httpd = socketserver.ThreadingTCPServer(("127.0.0.1", p), CopyHandler)
            break
        except OSError:
            continue
    else:
        raise SystemExit(f"ports {port}-{port + 29} are all busy")
    if p != port:
        print(f"port {port} is busy, using {p}", flush=True)
    port = p
    url = f"http://localhost:{port}{meta.get('start', '/')}"
    if background:
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        return httpd, url
    print(f"copy running at {url}  (Ctrl+C to stop)", flush=True)
    httpd.serve_forever()


def _full_shot(browser, url, path, width, errors=None):
    """Open url at this width, scroll to the end so lazy parts load, back to the top, full-page screenshot."""
    page = browser.new_page(viewport={"width": width, "height": 900})
    if errors is not None:
        page.on("pageerror", lambda e: errors.append(str(e)[:200]))
        # Chrome cancels a video's first request on purpose and goes on with byte ranges: that is not a failure
        page.on("requestfailed", lambda r: None if (r.resource_type == "media" and "ABORTED" in (r.failure or "")) else errors.append("failed: " + r.url[:160]))
        page.on("response", lambda r: r.status >= 400 and errors.append(f"{r.status}: {r.url[:160]}"))
    try:
        page.goto(url, wait_until="networkidle", timeout=60000)
    except Exception:
        page.wait_for_timeout(3000)
    h = page.evaluate("document.documentElement.scrollHeight")
    y = 0
    while y < h:
        y += 700
        page.mouse.wheel(0, 700)
        page.wait_for_timeout(250)
        h = page.evaluate("document.documentElement.scrollHeight")
    page.wait_for_timeout(1200)
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(800)
    page.screenshot(path=path, full_page=True)
    page.close()


def compare(out, port, width):
    """Screenshot the copy the same way as the original and put them side by side."""
    import cv2
    import numpy as np
    from playwright.sync_api import sync_playwright

    with open(os.path.join(out, "types.json")) as fh:
        meta = json.load(fh)
    orig = cv2.imread(os.path.join(out, "original.png"))
    # original.png is shot at the capture width; any other width gets a fresh live shot and its own file names
    tag = "" if orig is not None and orig.shape[1] == width else f"-{width}"
    httpd, url = serve(out, port, background=True)
    errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        if tag:
            _full_shot(browser, f"https://{meta['main']}{meta.get('start', '/')}", os.path.join(out, f"original{tag}.png"), width)
        _full_shot(browser, url, os.path.join(out, f"copy{tag}.png"), width, errors)
        browser.close()
    httpd.shutdown()

    a, b = cv2.imread(os.path.join(out, f"original{tag}.png")), cv2.imread(os.path.join(out, f"copy{tag}.png"))
    # A banner only the live site shows (cookie or country notice) pushes everything down: line the two up first.
    ga = cv2.cvtColor(cv2.resize(a, (a.shape[1] // 4, a.shape[0] // 4)), cv2.COLOR_BGR2GRAY).astype(np.float32)
    gb = cv2.cvtColor(cv2.resize(b, (b.shape[1] // 4, b.shape[0] // 4)), cv2.COLOR_BGR2GRAY).astype(np.float32)
    best, shift = None, 0
    for s in range(-60, 61):                            # up to 240 px either way
        x, y = (ga[s:], gb[:gb.shape[0] - s]) if s >= 0 else (ga[:ga.shape[0] + s], gb[-s:])
        n = min(x.shape[0], y.shape[0], 1500)
        if n < 50:
            continue
        cost = float(np.mean(np.abs(x[:n] - y[:n])))
        if best is None or cost < best:
            best, shift = cost, s * 4
    if shift > 0:
        b = cv2.copyMakeBorder(b, shift, 0, 0, 0, cv2.BORDER_CONSTANT, value=(255, 0, 255))
    elif shift < 0:
        a = cv2.copyMakeBorder(a, -shift, 0, 0, 0, cv2.BORDER_CONSTANT, value=(255, 0, 255))
    hh = max(a.shape[0], b.shape[0])
    pad = lambda img: cv2.copyMakeBorder(img, 0, hh - img.shape[0], 0, 0, cv2.BORDER_CONSTANT, value=(255, 0, 255))
    a2, b2 = pad(a), pad(b)
    diff = cv2.absdiff(a2, b2)
    score = 100 - 100 * float(np.count_nonzero(diff.max(axis=2) > 40)) / diff.shape[0] / diff.shape[1]
    side = np.hstack([a2, np.full((hh, 12, 3), 255, np.uint8), b2])
    scale = min(1.0, 7000 / side.shape[0], 2400 / side.shape[1])
    side = cv2.resize(side, (int(side.shape[1] * scale), int(side.shape[0] * scale)))
    cv2.imwrite(os.path.join(out, f"compare{tag}.png"), side)
    report = {"match_percent": round(score, 2), "shift_px": shift, "original_height": a.shape[0], "copy_height": b.shape[0], "errors": errors[:40]}
    with open(os.path.join(out, f"compare{tag}.json"), "w") as fh:
        json.dump(report, fh, indent=1)
    print(json.dumps(report, indent=1))
    print(os.path.join(out, f"compare{tag}.png"))
    behaviour(out, port, width, tag=tag)


def behaviour(out, port, width, stops=(0.0, 0.2, 0.4, 0.6, 0.8), tag=""):
    """Live side by side: the real site and the copy scrolled to the same points (scroll animations, sticky parts,
    videos), plus the JS errors each one throws. Writes scroll-compare.png and behaviour.json."""
    import cv2
    import numpy as np
    from playwright.sync_api import sync_playwright

    with open(os.path.join(out, "types.json")) as fh:
        meta = json.load(fh)
    httpd, copy_url = serve(out, port, background=True)
    live_url = f"https://{meta['main']}{meta.get('start', '/')}"
    shots, errs = {}, {}
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        for label, url in (("original", live_url), ("copy", copy_url)):
            print(f"behaviour: opening {label}", flush=True)
            page = browser.new_page(viewport={"width": width, "height": 900})
            errs[label] = []
            page.on("pageerror", lambda e, l=label: errs[l].append(str(e)[:160]))
            try:
                page.goto(url, wait_until="networkidle", timeout=60000)
            except Exception:
                page.wait_for_timeout(3000)
            shots[label] = []
            for stop in stops:
                page.evaluate(f"window.scrollTo(0, (document.documentElement.scrollHeight - innerHeight) * {stop})")
                page.wait_for_timeout(1500)            # let scroll-driven animations settle
                shots[label].append(cv2.imdecode(np.frombuffer(page.screenshot(timeout=20000, animations="disabled"), np.uint8), cv2.IMREAD_COLOR))
                print(f"  {label} {stop:.0%}", flush=True)
            page.close()
        browser.close()
    httpd.shutdown()
    rows, scores = [], []
    for a, b in zip(shots["original"], shots["copy"]):
        b = cv2.resize(b, (a.shape[1], a.shape[0]))
        scores.append(round(100 - 100 * float(np.count_nonzero(cv2.absdiff(a, b).max(axis=2) > 40)) / a.shape[0] / a.shape[1], 1))
        rows.append(np.hstack([a, np.full((a.shape[0], 12, 3), 255, np.uint8), b]))
    strip = np.vstack([np.vstack([r, np.full((12, r.shape[1], 3), 255, np.uint8)]) for r in rows])
    strip = cv2.resize(strip, (strip.shape[1] // 2, strip.shape[0] // 2))
    cv2.imwrite(os.path.join(out, f"scroll-compare{tag}.png"), strip)
    report = {"scroll_match_percent": scores, "js_errors_original": len(errs["original"]), "js_errors_copy": len(errs["copy"]),
              "copy_only_errors": [e for e in errs["copy"] if e not in errs["original"]][:15]}
    with open(os.path.join(out, f"behaviour{tag}.json"), "w") as fh:
        json.dump(report, fh, indent=1)
    print(json.dumps(report, indent=1))
    print(os.path.join(out, f"scroll-compare{tag}.png"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("url", nargs="?")
    ap.add_argument("--out")
    ap.add_argument("--pages", type=int, default=1)
    ap.add_argument("--width", type=int, default=1440)
    ap.add_argument("--also", default="1024,768,390", help="other screen widths to visit so their images and fonts are copied too; '' for none")
    ap.add_argument("--max-mb", type=int, default=400)
    ap.add_argument("--serve")
    ap.add_argument("--compare")
    ap.add_argument("--port", type=int, default=8790)
    a = ap.parse_args()
    if a.serve:
        return serve(a.serve, a.port)
    if a.compare:
        return compare(a.compare, a.port, a.width)
    if not a.url:
        sys.exit("give a URL, or --serve DIR / --compare DIR")
    url = a.url if "://" in a.url else "https://" + a.url
    out = a.out or os.path.join(os.getcwd(), "copyweb-" + re.sub(r"[^\w.-]+", "-", urlsplit(url).netloc))
    capture(url, out, max(1, a.pages), a.width, a.max_mb * 1024 * 1024, [int(x) for x in a.also.split(',') if x.strip()])
    print(out)


if __name__ == "__main__":
    main()
