#!/usr/bin/env python3
"""
Step 2: Crawl full hoimet.co Shopify catalog, all 95 collections,
filter short-sleeve & long-sleeve tees, and download primary/closeup/secondary-probe images.
"""

import csv
import json
import os
import re
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from PIL import Image
import urllib3

# Force IPv4 to avoid 1.3s IPv6 stall per connection on Shopify/Cloudflare CDN
_orig_getaddrinfo = socket.getaddrinfo
def _ipv4_getaddrinfo(*args, **kwargs):
    res = _orig_getaddrinfo(*args, **kwargs)
    v4 = [r for r in res if r[0] == socket.AF_INET]
    return v4 if v4 else res
socket.getaddrinfo = _ipv4_getaddrinfo

HTTP_POOL = urllib3.PoolManager(num_pools=8, maxsize=24, timeout=urllib3.Timeout(connect=8.0, read=25.0))

BASE_URL = "https://hoimet.co"
ROOT = Path("/home/antigravity/hoimet_studio")
DATA_DIR = ROOT / "data"
RAW_PRIMARY = ROOT / "raw_images" / "primary"
RAW_CLOSEUP = ROOT / "raw_images" / "closeup"
RAW_SEC_PROBE = ROOT / "raw_images" / "secondary_probe"

HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36"}

GENERIC_COLLECTION_HANDLES = {
    "frontpage",
    "ao-thun",
    "ao-thun-dai-tay",
    "ao-sweater",
    "sweater-nỉ-hai-da",
    "ao-hoodie-nỉ-hai-da",
    "ao-hoodie-zip-nỉ-hai-da",
    "ao-polo-relaxed-fit",
    "ao-ba-lỗ",
    "tui-tote",
}


def fetch_json(url: str, retries: int = 4) -> dict:
    last_err = None
    for attempt in range(retries):
        try:
            resp = HTTP_POOL.request("GET", url, headers=HEADERS)
            if resp.status >= 400:
                raise RuntimeError(f"HTTP {resp.status}")
            return json.loads(resp.data.decode("utf-8"))
        except Exception as e:
            last_err = e
            time.sleep(0.5 * (2 ** attempt))
    raise RuntimeError(f"Failed JSON fetch {url}: {last_err}")


def fetch_all_collections() -> list:
    cache = DATA_DIR / "collections_raw.json"
    if cache.exists() and cache.stat().st_size > 100:
        cols = json.loads(cache.read_text(encoding="utf-8"))
        print(f"[cache] Loaded {len(cols)} collections from {cache}", flush=True)
        return cols
    cols = []
    page = 1
    while True:
        data = fetch_json(f"{BASE_URL}/collections.json?limit=250&page={page}")
        batch = data.get("collections", [])
        if not batch:
            break
        cols.extend(batch)
        if len(batch) < 250:
            break
        page += 1
    cache.write_text(json.dumps(cols, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[crawl] Saved {len(cols)} collections -> {cache}", flush=True)
    return cols


def fetch_all_products() -> list:
    cache = DATA_DIR / "products_all_raw.json"
    if cache.exists() and cache.stat().st_size > 10000:
        prods = json.loads(cache.read_text(encoding="utf-8"))
        print(f"[cache] Loaded {len(prods)} products from {cache}", flush=True)
        return prods
    prods = []
    page = 1
    while True:
        data = fetch_json(f"{BASE_URL}/products.json?limit=250&page={page}")
        batch = data.get("products", [])
        if not batch:
            break
        prods.extend(batch)
        print(f"  products page {page}: +{len(batch)}", flush=True)
        if len(batch) < 250:
            break
        page += 1
        time.sleep(0.1)
    cache.write_text(json.dumps(prods, ensure_ascii=False), encoding="utf-8")
    print(f"[crawl] Saved {len(prods)} total products -> {cache}", flush=True)
    return prods


def fetch_collection_products(col: dict) -> tuple[str, list[int]]:
    handle = col["handle"]
    quoted = urllib.parse.quote(handle)
    pids = []
    page = 1
    while True:
        time.sleep(0.08)
        data = fetch_json(f"{BASE_URL}/collections/{quoted}/products.json?limit=250&page={page}")
        batch = data.get("products", [])
        if not batch:
            break
        pids.extend(p["id"] for p in batch)
        if len(batch) < 250:
            break
        page += 1
    return handle, pids


def fetch_collections_map(cols: list) -> dict:
    cache = DATA_DIR / "collections_map.json"
    if cache.exists() and cache.stat().st_size > 1000:
        cmap = json.loads(cache.read_text(encoding="utf-8"))
        if len(cmap.get("collection_to_products", {})) >= len(cols):
            print(f"[cache] Loaded collections_map ({len(cmap['collection_to_products'])} collections)", flush=True)
            return cmap

    c2p = {}
    p2c = {}
    cmeta = {c["handle"]: {"id": c["id"], "title": c["title"], "products_count": c.get("products_count")} for c in cols}
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = {ex.submit(fetch_collection_products, c): c["handle"] for c in cols}
        done = 0
        for fut in as_completed(futs):
            handle, pids = fut.result()
            c2p[handle] = pids
            for pid in pids:
                p2c.setdefault(str(pid), []).append(handle)
            done += 1
            if done % 20 == 0 or done == len(cols):
                print(f"  collections mapped: {done}/{len(cols)}", flush=True)

    cmap = {
        "collection_meta": cmeta,
        "collection_to_products": c2p,
        "product_to_collections": p2c,
    }
    cache.write_text(json.dumps(cmap, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[crawl] Saved collections_map -> {cache}", flush=True)
    return cmap


def ascii_safe(text: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9_-]+", "-", text)
    s = re.sub(r"-+", "-", s).strip("-")
    return s or "item"


def normalize_core_title(title: str) -> str:
    t = title.strip()
    prefixes = [
        r"^Áo Thun Relaxed Fit\s+",
        r"^Áo Thun Dài Tay\s+",
        r"^Áo Dài Tay\s+",
        r"^Áo Thun Đầu Năm\s+",
        r"^Áo Thun Dài\s+",
        r"^Áo Thun\s+",
    ]
    for pat in prefixes:
        t2 = re.sub(pat, "", t, flags=re.IGNORECASE)
        if t2 != t:
            t = t2
            break
    # Strip trailing SKU codes like HN1048HN
    t = re.sub(r"\s+[A-Z]{2,4}\d{3,5}[A-Z0-9]*$", "", t).strip()
    return t


def pick_thematic_collection(tags: list[str], col_handles: list[str], cmeta: dict) -> str:
    clean_tags = [t for t in tags if t not in ("Áo Thun Dài Tay", "Áo Thun Relaxed Fit", "Áo Thun")]
    if clean_tags:
        return clean_tags[0]
    for h in col_handles:
        if h not in GENERIC_COLLECTION_HANDLES and not h.startswith("ao-dai-tay-"):
            return cmeta.get(h, {}).get("title", h)
    for h in col_handles:
        if h not in GENERIC_COLLECTION_HANDLES:
            return cmeta.get(h, {}).get("title", h)
    return "Uncategorized"


def classify_img_filename(url: str) -> str:
    fn = url.split("/")[-1].split("?")[0].lower()
    if "c_nsau" in fn or "cansau" in fn:
        return "closeup_back"
    if "c_ntay" in fn or re.match(r"^(den|kem|tr_ng|h_ng|navy|d_|vang|ghi)tay(_|[0-9a-f]{4,})", fn) or "tayc_n" in fn:
        return "closeup_sleeve"
    if "c_n1" in fn or "c_nc" in fn or "c_nl_ng" in fn or "c_nng_c" in fn or "c_n2" in fn:
        return "closeup_chest_or_neck"
    if "sau" in fn:
        return "full_back"
    if "tr_c" in fn or "truoc" in fn or "mockupaothundaitay" in fn:
        return "full_front"
    return "other"


def select_tee_images(p: dict) -> tuple[str, str, str, str]:
    """
    Returns (primary_url, closeup_url, secondary_url, primary_side_hint)
    within the first hero colorway block (imgs[0..5]).
    """
    imgs = p.get("images", [])
    if not imgs:
        return "", "", "", "unknown"
    hero_block = imgs[:5]
    roles = [(im["src"], classify_img_filename(im["src"])) for im in hero_block]

    # Pick primary full-shirt image
    primary_url = roles[0][0]
    primary_role = roles[0][1]
    if primary_role in ("closeup_back", "closeup_sleeve", "closeup_chest_or_neck"):
        for src, r in roles:
            if r in ("full_back", "full_front"):
                primary_url = src
                primary_role = r
                break

    side_hint = "back" if primary_role == "full_back" else ("front" if primary_role == "full_front" else "unknown")

    # Closeup straight back (`c_nsau`) only when primary is back
    closeup_url = ""
    if side_hint == "back":
        for src, r in roles:
            if r == "closeup_back":
                closeup_url = src
                break

    # Secondary opposite full-shirt side
    secondary_url = ""
    want_role = "full_front" if side_hint == "back" else ("full_back" if side_hint == "front" else None)
    if want_role:
        for src, r in roles:
            if r == want_role and src != primary_url:
                secondary_url = src
                break

    return primary_url, closeup_url, secondary_url, side_hint


def add_width_param(url: str, width: int) -> str:
    if not url:
        return ""
    sep = "&" if "?" in url else "?"
    return f"{url}{sep}width={width}"


def download_and_verify(url: str, dest: Path, retries: int = 3) -> tuple[bool, str]:
    if not url:
        return True, "skip_empty"
    if dest.exists() and dest.stat().st_size > 1500:
        return True, "cached"

    tmp = dest.with_suffix(dest.suffix + ".tmp")
    last_err = None
    for attempt in range(retries):
        try:
            resp = HTTP_POOL.request("GET", url, headers=HEADERS)
            if resp.status >= 400:
                raise RuntimeError(f"HTTP {resp.status}")
            tmp.write_bytes(resp.data)
            with Image.open(tmp) as im:
                im.verify()
            tmp.replace(dest)
            return True, "downloaded"
        except Exception as e:
            last_err = str(e)
            if tmp.exists():
                tmp.unlink(missing_ok=True)
            time.sleep(0.4 * (attempt + 1))
    return False, f"failed:{last_err}"


def main():
    for d in (DATA_DIR, RAW_PRIMARY, RAW_CLOSEUP, RAW_SEC_PROBE):
        d.mkdir(parents=True, exist_ok=True)

    cols = fetch_all_collections()
    prods = fetch_all_products()
    cmap = fetch_collections_map(cols)
    c2p = cmap["collection_to_products"]
    p2c = cmap["product_to_collections"]
    cmeta = cmap["collection_meta"]

    ao_thun_ids = set(c2p.get("ao-thun", []))
    dai_tay_ids = set(c2p.get("ao-thun-dai-tay", []))

    catalog = []
    seen_ids = set()
    for p in prods:
        pid = p["id"]
        ptype = p.get("product_type", "")
        is_short = (pid in ao_thun_ids) or (ptype == "Áo Thun Relaxed Fit")
        is_long = (pid in dai_tay_ids) or (ptype == "Áo Thun Dài Tay")
        if not (is_short or is_long):
            continue
        if pid in seen_ids:
            continue
        seen_ids.add(pid)

        garment_cat = "ao_thun_dai_tay" if is_long else "ao_thun_ngan_tay"
        prefix = "long" if is_long else "short"
        key = f"{prefix}_{pid}_{ascii_safe(p['handle'])[:48]}"

        tags = p.get("tags", [])
        col_handles = p2c.get(str(pid), [])
        thematic = pick_thematic_collection(tags, col_handles, cmeta)

        colors, sizes = [], []
        for opt in p.get("options", []):
            n = opt.get("name", "").lower()
            if "màu" in n or "color" in n:
                colors = opt.get("values", [])
            elif "cỡ" in n or "size" in n:
                sizes = opt.get("values", [])

        v0 = p["variants"][0] if p.get("variants") else {}
        primary_url, closeup_url, secondary_url, side_hint = select_tee_images(p)

        catalog.append({
            "key": key,
            "id": pid,
            "garment_category": garment_cat,
            "product_type": ptype,
            "title": p["title"],
            "design_core_title": normalize_core_title(p["title"]),
            "handle": p["handle"],
            "url": f"{BASE_URL}/products/{p['handle']}",
            "sku": v0.get("sku", ""),
            "price": v0.get("price", ""),
            "compare_at_price": v0.get("compare_at_price", ""),
            "tags": tags,
            "collections": col_handles,
            "thematic_collection": thematic,
            "colors": colors,
            "sizes": sizes,
            "hero_color": colors[0] if colors else "",
            "primary_side_hint": side_hint,
            "primary_image_url": primary_url,
            "closeup_image_url": closeup_url,
            "secondary_image_url": secondary_url,
            "total_images": len(p.get("images", [])),
        })

    # Sort consistently: short tees then long tees, by thematic_collection, title
    catalog.sort(key=lambda r: (r["garment_category"], r["thematic_collection"], r["title"]))

    cat_json = DATA_DIR / "tees_catalog.json"
    cat_json.write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")

    cat_csv = DATA_DIR / "tees_catalog.csv"
    csv_fields = [
        "key", "id", "garment_category", "product_type", "title", "design_core_title",
        "thematic_collection", "tags", "collections", "handle", "url", "sku",
        "price", "compare_at_price", "hero_color", "colors", "sizes",
        "primary_side_hint", "primary_image_url", "closeup_image_url",
        "secondary_image_url", "total_images",
    ]
    with open(cat_csv, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=csv_fields)
        w.writeheader()
        for r in catalog:
            row = dict(r)
            for list_k in ("tags", "collections", "colors", "sizes"):
                row[list_k] = " | ".join(row[list_k])
            w.writerow(row)

    short_cnt = sum(1 for r in catalog if r["garment_category"] == "ao_thun_ngan_tay")
    long_cnt = sum(1 for r in catalog if r["garment_category"] == "ao_thun_dai_tay")
    print(f"[catalog] Structured {len(catalog)} tees (short={short_cnt}, long={long_cnt}) -> {cat_json} & {cat_csv}")

    # Build download job list
    jobs = []
    for r in catalog:
        k = r["key"]
        if r["primary_image_url"]:
            jobs.append(("primary", k, r["primary_image_url"], RAW_PRIMARY / f"{k}.png"))
        if r["closeup_image_url"]:
            jobs.append(("closeup", k, r["closeup_image_url"], RAW_CLOSEUP / f"{k}.png"))
        if r["secondary_image_url"]:
            jobs.append(("sec_probe", k, add_width_param(r["secondary_image_url"], 500), RAW_SEC_PROBE / f"{k}.png"))

    print(f"[download] Dispatching {len(jobs)} image jobs across 16 threads...")
    stats = {"downloaded": 0, "cached": 0, "failed": 0}
    failures = []
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=16) as ex:
        fut_map = {ex.submit(download_and_verify, url, dest): (kind, k, url, dest) for kind, k, url, dest in jobs}
        done = 0
        for fut in as_completed(fut_map):
            kind, k, url, dest = fut_map[fut]
            ok, msg = fut.result()
            if ok:
                stats[msg] = stats.get(msg, 0) + 1
            else:
                stats["failed"] += 1
                failures.append({"kind": kind, "key": k, "url": url, "error": msg})
            done += 1
            if done % 400 == 0 or done == len(jobs):
                elapsed = time.time() - t0
                print(f"  progress: {done}/{len(jobs)} ({elapsed:.1f}s) | {stats}")

    if failures:
        (DATA_DIR / "download_failures.json").write_text(json.dumps(failures, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[WARN] {len(failures)} download failures saved to data/download_failures.json")
    else:
        print("[OK] 0 download failures!")


if __name__ == "__main__":
    main()
