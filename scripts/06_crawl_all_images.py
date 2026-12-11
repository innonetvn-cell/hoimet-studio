#!/usr/bin/env python3
"""
Step 6.1: Full image crawl of hoimet.co (reference corpus for the model-mockup system prompts).

Stages (resumable; every stage skips work already on disk):
  inventory : refresh the whole product catalog (/products.json) and enumerate EVERY image URL
              (product images + homepage + collection pages + pages + blogs + sitemaps)
              -> data/image_inventory.json
  thumbs    : download a small thumbnail (width=320) of every unique image
              -> raw_images/all_thumbs/<sha1[:16]>.jpg   (gitignored)
  site      : download full-size (<=1600px wide) images that are NOT plain product-catalog images
              (homepage, banners, collection/page/blog art) -> raw_images/site_images/ (gitignored)

  python3 scripts/06_crawl_all_images.py inventory thumbs site
"""

import argparse
import hashlib
import json
import re
import socket
import sys
import time
import urllib.parse
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import urllib3

_orig = socket.getaddrinfo
socket.getaddrinfo = lambda *a, **k: ([r for r in _orig(*a, **k) if r[0] == socket.AF_INET] or _orig(*a, **k))

ROOT = Path("/home/antigravity/hoimet_studio")
DATA = ROOT / "data"
THUMBS = ROOT / "raw_images" / "all_thumbs"
SITE = ROOT / "raw_images" / "site_images"
INV = DATA / "image_inventory.json"
BASE = "https://hoimet.co"
HDR = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36"}
POOL = urllib3.PoolManager(num_pools=8, maxsize=48, timeout=urllib3.Timeout(connect=8.0, read=30.0), retries=False)
IMG_RE = re.compile(r'(?:https?:)?//[^\s"\'<>()]+?\.(?:jpg|jpeg|png|webp)(?:\?[^\s"\'<>()]*)?', re.I)


def get(url: str, retries: int = 4) -> bytes | None:
    for a in range(retries):
        try:
            r = POOL.request("GET", url, headers=HDR)
            if r.status == 200:
                return r.data
            if r.status in (404, 410):
                return None
        except Exception:
            pass
        time.sleep(0.6 * (a + 1))
    return None


def norm_url(u: str) -> str:
    if u.startswith("//"):
        u = "https:" + u
    p = urllib.parse.urlsplit(u)
    host = p.netloc
    path = p.path
    # hoimet.co/cdn/shop/files/X  ==  cdn.shopify.com/s/files/1/1005/9585/9737/files/X
    m = re.search(r"/(?:cdn/shop|s/files/1/1005/9585/9737)/(files|products)/(.+)$", path)
    if m and ("hoimet.co" in host or "cdn.shopify.com" in host):
        path = f"/s/files/1/1005/9585/9737/{m.group(1)}/{m.group(2)}"
        host = "cdn.shopify.com"
    return f"https://{host}{path}"


def key(u: str) -> str:
    return hashlib.sha1(u.encode()).hexdigest()[:16]


def with_params(u: str, **q) -> str:
    return u + ("&" if "?" in u else "?") + urllib.parse.urlencode(q)


# ---------------------------------------------------------------- inventory
def refresh_products() -> list[dict]:
    out, page = [], 1
    while True:
        b = get(f"{BASE}/products.json?limit=250&page={page}")
        if not b:
            break
        items = json.loads(b).get("products", [])
        if not items:
            break
        out.extend(items)
        print(f"  products page {page}: +{len(items)} (total {len(out)})", flush=True)
        page += 1
    return out


def sitemap_locs(url: str) -> list[str]:
    b = get(url)
    return re.findall(r"<loc>([^<]+)</loc>", b.decode("utf8", "ignore")) if b else []


def stage_inventory():
    import gzip
    images: dict[str, dict] = {}

    def add(u, source, **meta):
        nu = norm_url(u)
        rec = images.setdefault(nu, {"url": nu, "sources": [], "w": None, "h": None})
        rec["sources"].append({"type": source, **meta})
        if meta.get("w"):
            rec["w"], rec["h"] = meta["w"], meta["h"]

    prods = refresh_products()
    if len(prods) < 2000:  # fallback to the earlier compressed dump
        prods = json.load(gzip.open(DATA / "products_all_raw.json.gz"))
        print("  using cached catalog dump:", len(prods))
    for p in prods:
        for im in p.get("images", []):
            add(im["src"], "product", handle=p["handle"], title=p["title"], position=im.get("position"),
                w=im.get("width"), h=im.get("height"), product_type=p.get("product_type"))
    n_prod = len(images)
    print(f"  product images: {n_prod} unique urls", flush=True)

    pages = [BASE + "/"]
    cols = json.loads(get(BASE + "/collections.json?limit=250") or b'{"collections":[]}').get("collections", [])
    for c in cols:
        if c.get("image"):
            add(c["image"]["src"], "collection_image", handle=c["handle"])
        pages.append(f"{BASE}/collections/{c['handle']}")
    for sm in sitemap_locs(BASE + "/sitemap.xml"):
        sm = sm.replace("&amp;", "&")
        if "sitemap_pages" in sm or "sitemap_blogs" in sm or "sitemap_collections" in sm:
            pages.extend(l for l in sitemap_locs(sm) if "/products/" not in l)
    pages = list(dict.fromkeys(pages))
    # blog index pages -> articles
    extra = []
    for p in pages:
        if "/blogs/" in p and p.count("/") == 4:
            html = (get(p) or b"").decode("utf8", "ignore")
            extra += [BASE + m for m in re.findall(r'href="(/blogs/[^"#?]+/[^"#?]+)"', html)]
    pages = list(dict.fromkeys(pages + extra))
    print(f"  html pages to scan: {len(pages)}", flush=True)

    def scan(page):
        html = (get(page) or b"").decode("utf8", "ignore")
        found = set()
        for m in IMG_RE.findall(html.replace("\\/", "/")):
            if "cdn" in m or "shopify" in m:
                found.add(m)
        return page, found

    with ThreadPoolExecutor(12) as ex:
        for fut in as_completed([ex.submit(scan, p) for p in pages]):
            page, found = fut.result()
            for u in found:
                add(u, "page", page=page.replace(BASE, "") or "/")
    # drop theme assets (icons etc.) but keep /files/ (merchant uploads)
    images = {u: r for u, r in images.items() if "/files/" in u or "/products/" in u}
    for r in images.values():
        r["sources"] = r["sources"][:6]
        r["is_product_catalog"] = all(s["type"] == "product" for s in r["sources"])
    INV.write_text(json.dumps(list(images.values()), ensure_ascii=False), encoding="utf-8")
    n_site = sum(1 for r in images.values() if not r["is_product_catalog"])
    print(f"[inventory] {len(images)} unique images | {n_prod} product | {n_site} also/only on site pages -> {INV}")


# ---------------------------------------------------------------- downloads
def stage_thumbs(width: int, workers: int):
    inv = json.loads(INV.read_text(encoding="utf-8"))
    THUMBS.mkdir(parents=True, exist_ok=True)
    todo = [r["url"] for r in inv if not (THUMBS / f"{key(r['url'])}.jpg").exists()]
    print(f"[thumbs] {len(inv)} images, {len(todo)} to download", flush=True)
    done = fail = 0
    t0 = time.time()

    def job(u):
        b = get(with_params(u, width=width, format="jpg"), retries=3)
        if b and len(b) > 200:
            (THUMBS / f"{key(u)}.jpg").write_bytes(b)
            return True
        return False

    with ThreadPoolExecutor(workers) as ex:
        futs = [ex.submit(job, u) for u in todo]
        for i, f in enumerate(as_completed(futs), 1):
            if f.result():
                done += 1
            else:
                fail += 1
            if i % 2000 == 0:
                print(f"  {i}/{len(todo)} ok={done} fail={fail} {i / (time.time() - t0):.1f}/s", flush=True)
    print(f"[thumbs] finished ok={done} fail={fail}")


def stage_site(workers: int):
    inv = json.loads(INV.read_text(encoding="utf-8"))
    SITE.mkdir(parents=True, exist_ok=True)
    todo = [r["url"] for r in inv if not r["is_product_catalog"]]
    print(f"[site] {len(todo)} non-catalog images", flush=True)

    def job(u):
        dst = SITE / f"{key(u)}.jpg"
        if dst.exists():
            return True
        b = get(with_params(u, width=1600, format="jpg"))
        if b and len(b) > 500:
            dst.write_bytes(b)
            return True
        return False

    with ThreadPoolExecutor(workers) as ex:
        ok = sum(1 for f in as_completed([ex.submit(job, u) for u in todo]) if f.result())
    print(f"[site] downloaded {ok}/{len(todo)} -> {SITE}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stages", nargs="+", choices=["inventory", "thumbs", "site"])
    ap.add_argument("--thumb-width", type=int, default=320)
    ap.add_argument("--workers", type=int, default=32)
    a = ap.parse_args()
    for s in a.stages:
        if s == "inventory":
            stage_inventory()
        elif s == "thumbs":
            stage_thumbs(a.thumb_width, a.workers)
        elif s == "site":
            stage_site(a.workers)


if __name__ == "__main__":
    main()
