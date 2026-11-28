import collections
import glob
import html
import json
import mimetypes
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.parse
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"


def curl_bytes(args):
    proc = subprocess.run(["curl", "-s", "-L", "--compressed", "-A", UA] + args, capture_output=True, timeout=90)
    if proc.returncode != 0:
        raise RuntimeError("curl failed: " + proc.stderr.decode("utf-8", "replace").strip())
    return proc.stdout


def curl(args):
    return curl_bytes(args).decode("utf-8", "replace")


def download(url):
    path = urllib.parse.urlparse(url).path
    suffix = Path(path).suffix.lower()
    if suffix not in (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"):
        suffix = ".png"
    target = os.path.join(tempfile.gettempdir(), "lens_input_" + str(int(time.time())) + suffix)
    data = curl_bytes(["-o", target, url])
    if not os.path.isfile(target) or os.path.getsize(target) < 1000:
        raise RuntimeError("download failed: " + url)
    return Path(target)


def resolve_image(value):
    if value:
        if value.startswith(("http://", "https://")):
            return download(value)
        p = Path(value).expanduser()
        if not p.is_file():
            raise RuntimeError("file not found: " + str(p))
        return p
    root = os.environ.get("LOCALAPPDATA", "")
    session_id = os.environ.get("CLAUDE_SESSION_ID", "")
    patterns = []
    if session_id:
        patterns.append(os.path.join(root, "Temp", "claude", "*", session_id, "images", "*"))
    patterns.extend([
        os.path.join(root, "Temp", "claude", "*", "*", "images", "*"),
        os.path.expanduser("~/.claude/paste-cache/*"),
        os.path.join(root, "Temp", "claude", "*", "*", "*"),
    ])
    found = []
    for pattern in patterns:
        group = [f for f in glob.glob(pattern) if os.path.isfile(f) and os.path.getsize(f) > 1000 and not f.lower().endswith((".json", ".txt", ".log"))]
        if group:
            found = group
            break
    if not found:
        raise RuntimeError("no pasted image found; pass a path or URL")
    now = time.time()
    fresh = [f for f in found if now - os.path.getmtime(f) < 900]
    pool = fresh if fresh else found
    return Path(max(pool, key=os.path.getmtime))


def upload(image):
    suffix = image.suffix.lower()
    mime = {".webp": "image/webp", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".bmp": "image/bmp"}.get(suffix, mimetypes.guess_type(str(image))[0] or "application/octet-stream")
    request = '{"blocks":[{"block":"b-page_type_search-by-image__link"}]}'
    url = "https://yandex.com/images/search?rpt=imageview&format=json&request=" + urllib.parse.quote(request, safe="")
    raw = curl(["-F", "upfile=@" + str(image) + ";type=" + mime, url])
    data = json.loads(raw)
    params = data["blocks"][0]["params"]
    return params["cbirId"], params.get("originalImageUrl", "")


def fetch(cbir_id):
    url = "https://yandex.com.tr/gorsel/search?rpt=imageview&cbir_id=" + urllib.parse.quote(cbir_id, safe="")
    return curl([url])


def unescape(value):
    try:
        return json.loads('"' + value + '"')
    except Exception:
        return value


STOP_WORDS = set("""pin pins idea ideas board boards image images created shedevrum youtube wikipedia pinterest
search gorsel google bing xiaohongshu reddit tumblr twitter instagram facebook tiktok linkedin amazon ebay
foto photo photos picture pictures video videos wallpaper wallpapers edit edits art artwork fanart cosplay
profile avatar avatars indir download free hd 4k 2024 2025 2026 onlyfans leaked nude porn sexy hot
görsele göre arama benzer türdeki ürünler metin tanıyıp çevirme internet üzerinden benzersizlik kontrolü
kopya içeriği belirleme yandex görsel giyim sitesi sayfası kullanıcının kullanıcı pano
male actors under age gap aesthetic curly 90s poster jpg png easy things
sadik çamur at izi kalsın haberleri haber magazin dakika con về de da ein eine und der die das
pour avec dans sur les des du une un von auf mit im at to of a an by as is it its the and for with from
sosyal medya sevgisizliğin gibi burada nasıl neden ne zaman bu şu bir ve veya ile için""".split())


def score_names(page):
    fields = []
    for match in re.finditer(r'"(?:title|description|text)":"((?:\\.|[^"\\]){4,220})"', page):
        try:
            fields.append(unescape(match.group(1)))
        except Exception:
            pass
    for match in re.finditer(r'https?://[^" ]*?(?:bing\.net|google\.com)[^" ]*?[?&]q=([^&"]+)', page, re.I):
        query = urllib.parse.unquote_plus(match.group(1)).strip()
        if 3 < len(query) < 60:
            fields.extend([query] * 3)
    votes = collections.Counter()
    display = {}
    for value in fields:
        value = re.sub(r"\[[^\]]*\]|\([^\)]*\)", " ", value)
        value = re.sub(r"[^\w\s\u00C0-\u024F\u0400-\u04FF\u4E00-\u9FFF\-]", " ", value)
        parts = [word for word in re.split(r"\s+", value.strip()) if word]
        used = set()
        for size in (3, 2):
            for index in range(len(parts) - size + 1):
                words = parts[index:index + size]
                lowered = [word.lower() for word in words]
                if any(word in STOP_WORDS for word in lowered) or any(len(word) < 2 for word in words):
                    continue
                key = " ".join(lowered)
                if key in used:
                    continue
                used.add(key)
                votes[key] += size
                if key not in display or sum(c.isupper() for c in " ".join(words)) > sum(c.isupper() for c in display[key]):
                    display[key] = " ".join(words)
    ranked = []
    for key, score in votes.most_common(30):
        if any(word in STOP_WORDS for word in key.split()):
            continue
        ranked.append((display[key], score))
        if len(ranked) == 5:
            break
    return ranked


def parse(page):
    page = html.unescape(page)
    entities = []
    pattern = r'"entityId":"[^"]+","title":"((?:\\.|[^"\\])*)"(?:,"subtitle":"((?:\\.|[^"\\])*)")?'
    for match in re.finditer(pattern, page):
        title = unescape(match.group(1)).strip()
        raw_subtitle = match.group(2)
        subtitle = unescape(raw_subtitle).strip() if raw_subtitle else ""
        if title and title not in [e[0] for e in entities]:
            entities.append((title, subtitle))
    similar = []
    seen = set()
    for match in re.finditer(r'"title":"((?:\\.|[^"\\]){5,180})","linkUrl":"', page):
        title = unescape(match.group(1)).strip()
        low = title.lower()
        if not title or title in seen or low.startswith(("yandex", "görsele göre", "http")):
            continue
        seen.add(title)
        similar.append(title)
    return entities, similar, score_names(page)


def main():
    image = resolve_image(sys.argv[1] if len(sys.argv) > 1 else "")
    cbir_id, original = upload(image)
    page = fetch(cbir_id)
    entities, similar, ranked = parse(page)
    print("IMAGE: " + str(image))
    if original:
        print("UPLOAD: " + original)
    if ranked:
        print("ANSWER: " + ranked[0][0])
        for name, score in ranked[1:4]:
            print("ALSO: " + name + " (" + str(score) + ")")
    if entities:
        for title, subtitle in entities[:3]:
            print("ENTITY: " + title + (" | " + subtitle if subtitle else ""))
    if not entities and not ranked:
        print("ERROR: no visual matches returned")
        return 1
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print("ERROR: " + str(exc))
        sys.exit(1)
