#!/usr/bin/env python3
"""
STAGE 5 - automated AI model photos (print painted by the image model) with OCR QA, retries and a fallback.

Input: the folder written by `04_model_mockup.py` (plan mode): model_plan.json, {cid}_model_prompt.txt,
       {cid}_print_prompt.txt, {cid}_print_ref.png.

Per concept:
  pass 1  blank-shirt photo      (prompt only)                       -> {cid}_blank_photo.jpg
  pass 2  print pass             (blank photo + print_ref as refs)   -> candidate
  gate    model_verify.py (Tesseract vie+eng on the shirt) - every headline AND every small line must read back
  retry   up to --max-tries print passes; the best-scoring candidate is kept
  fallback if nothing passes: --fallback code (default) composites the exact-text artwork with 04's compose mode and
           flags the concept `code_fallback`; --fallback best keeps the best AI candidate and flags it `needs_review`.

Backends
  gemini  REST generateContent, needs $GEMINI_API_KEY (default model gemini-3-pro-image-preview = Nano Banana Pro;
          override with --gemini-model). Handles image references. NOT exercised in CI: no key was available.
  flow    the user's remote Google Flow MCP server ($GFLOW_BEARER_TOKEN). Text-to-image only here: Flow reads
          reference_images from the SERVER's disk, which this machine cannot write to, so the print pass (needs two
          reference images) is not possible; pass 1 works. Flow has no Nano Banana 3 (nano2 / nano2-lite / nano-pro).
  none    no generation, only verify photos already present ({cid}_model_ai_*.jpg) and write the QA report.

    python3 pipeline/05_generate_model_photos.py concepts.json --dir <out>/model_mockups --backend gemini
    python3 pipeline/05_generate_model_photos.py concepts.json --dir <out>/model_mockups --backend none   # QA only
"""
import argparse
import base64
import glob
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import requests

PIPE = Path(__file__).resolve().parent


def _load(name: str, fname: str):
    sp = importlib.util.spec_from_file_location(name, PIPE / fname)
    mod = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(mod)
    return mod


# ------------------------------------------------------------------ backends
class Gemini:
    def __init__(self, model: str):
        self.key = os.environ.get("GEMINI_API_KEY")
        if not self.key:
            sys.exit("[ERROR] GEMINI_API_KEY is not set")
        self.url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    def image(self, prompt: str, refs: list[Path], out: Path, aspect: str = "3:4") -> bool:
        parts = [{"text": prompt}]
        for r in refs:
            mime = "image/png" if r.suffix.lower() == ".png" else "image/jpeg"
            parts.append({"inline_data": {"mime_type": mime, "data": base64.b64encode(r.read_bytes()).decode()}})
        body = {"contents": [{"parts": parts}],
                "generationConfig": {"responseModalities": ["IMAGE", "TEXT"], "imageConfig": {"aspectRatio": aspect}}}
        r = requests.post(self.url, headers={"x-goog-api-key": self.key}, json=body, timeout=240)
        if r.status_code != 200:
            print(f"    [gemini] HTTP {r.status_code}: {r.text[:200]}")
            return False
        for cand in r.json().get("candidates", []):
            for p in cand.get("content", {}).get("parts", []):
                d = p.get("inlineData") or p.get("inline_data")
                if d and d.get("data"):
                    out.write_bytes(base64.b64decode(d["data"]))
                    return True
        print("    [gemini] no image in response")
        return False


class Flow:
    URL = "https://mmpnx6.taile9535c.ts.net:10000/mcp"

    def __init__(self, model: str, profile: str):
        tok = os.environ.get("GFLOW_BEARER_TOKEN")
        if not tok:
            sys.exit("[ERROR] GFLOW_BEARER_TOKEN is not set")
        self.model, self.profile = model, profile
        self.h = {"Authorization": "Bearer " + tok, "Content-Type": "application/json",
                  "Accept": "application/json, text/event-stream"}
        self.sid, self.n = None, 0
        self._rpc("initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                                 "clientInfo": {"name": "livay-05", "version": "1"}})
        requests.post(self.URL, headers=self._h(), json={"jsonrpc": "2.0", "method": "notifications/initialized"}, timeout=30)

    def _h(self):
        return {**self.h, **({"Mcp-Session-Id": self.sid} if self.sid else {})}

    def _rpc(self, method, params):
        self.n += 1
        r = requests.post(self.URL, headers=self._h(), json={"jsonrpc": "2.0", "id": self.n, "method": method, "params": params},
                          timeout=600)
        self.sid = r.headers.get("Mcp-Session-Id") or self.sid
        t = r.text
        if "data:" in t:
            t = [ln[5:] for ln in t.splitlines() if ln.startswith("data:")][-1]
        return json.loads(t) if t.strip() else {}

    def image(self, prompt: str, refs: list[Path], out: Path, aspect: str = "3:4") -> bool:
        if refs:
            print("    [flow] reference images cannot be uploaded to the remote server from here - skipped")
            return False
        j = self._rpc("tools/call", {"name": "gflow_generate_image", "arguments": {
            "prompt": prompt, "model": self.model, "aspect": aspect, "count": 1, "profile": self.profile, "wait": True}})
        txt = json.dumps(j, ensure_ascii=False)
        # the server answers with media ids / paths; download via /v1/files/<profile>/<media_id>
        import re
        m = re.search(r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})", txt)
        if not m:
            print("    [flow] no media id in reply:", txt[:200])
            return False
        base = self.URL.rsplit("/mcp", 1)[0]
        r = requests.get(f"{base}/v1/files/{self.profile}/{m.group(1)}", headers={"Authorization": self.h["Authorization"]}, timeout=120)
        if r.status_code != 200:
            print("    [flow] download HTTP", r.status_code)
            return False
        out.write_bytes(r.content)
        return True


# ------------------------------------------------------------------ pipeline
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec_json")
    ap.add_argument("--dir", required=True, help="model_mockups folder written by 04_model_mockup.py (plan mode)")
    ap.add_argument("--backend", choices=["gemini", "flow", "none"], default="none")
    ap.add_argument("--gemini-model", default="gemini-3-pro-image-preview")
    ap.add_argument("--flow-model", default="nano-pro")
    ap.add_argument("--flow-profile", default="innonet")
    ap.add_argument("--max-tries", type=int, default=3)
    ap.add_argument("--min", type=int, default=82, help="OCR fuzzy threshold")
    ap.add_argument("--fallback", choices=["code", "best"], default="code")
    ap.add_argument("--cid", action="append", help="only these concept ids")
    ap.add_argument("--regen", action="store_true", help="ignore existing photos and generate again")
    ap.add_argument("--out-dir", help="dir with rendered artworks (needed for the code fallback)")
    a = ap.parse_args()

    d = Path(a.dir)
    raw = json.loads(Path(a.spec_json).read_text(encoding="utf-8"))
    specs = {s["concept_id"]: s for s in (raw if isinstance(raw, list) else [raw])}
    plan = json.loads((d / "model_plan.json").read_text(encoding="utf-8"))
    ver = _load("mv05", "model_verify.py")
    be = Gemini(a.gemini_model) if a.backend == "gemini" else Flow(a.flow_model, a.flow_profile) if a.backend == "flow" else None

    report = []
    for pl in plan:
        cid = pl["concept_id"]
        if a.cid and cid not in a.cid:
            continue
        spec = specs[cid]
        slug = {"Đen": "den", "Trắng": "trang", "Kem": "kem", "Ghi": "ghi", "Navy": "navy"}.get(pl["shirt_color"], "mau")
        final = d / f"{cid}_model_ai_{slug}.jpg"
        blank = d / f"{cid}_blank_photo.jpg"
        ref = d / f"{cid}_print_ref.png"
        row = {"concept_id": cid, "color": pl["shirt_color"], "tries": [], "status": None}
        print(f"[{cid}] {pl['shirt_color']} / {pl['scene_id']}")

        # pass 1: blank-shirt photo
        if be and (a.regen or not blank.exists()):
            ok = be.image((d / f"{cid}_model_prompt.txt").read_text(encoding="utf-8"), [], blank)
            print(f"    blank photo: {'ok' if ok else 'FAILED'}")
        if not blank.exists():
            row["status"] = "no_blank_photo"
            report.append(row)
            continue

        # pass 2: print pass + OCR gate + retries
        cands = [final] if (not be and final.exists()) else []
        best, best_score = None, -1.0
        n_try = a.max_tries if be else len(cands)
        for t in range(n_try):
            if be:
                cand = d / f"{cid}_cand{t + 1}.jpg"
                if not be.image((d / f"{cid}_print_prompt.txt").read_text(encoding="utf-8"), [blank, ref], cand):
                    row["tries"].append({"try": t + 1, "error": "generation failed"})
                    time.sleep(2)
                    continue
            else:
                cand = cands[t]
            r = ver.verify(spec, str(cand), a.min)
            sc = sum(u["score"] for u in r["units"]) / max(1, len(r["units"]))
            row["tries"].append({"try": t + 1, "pass": r["pass"], "mean_score": round(sc, 1), "bad_small": r["bad_small"],
                                 "big_ok": r["big_ok"], "file": cand.name})
            print(f"    try {t + 1}: {'PASS' if r['pass'] else 'FAIL'} mean={sc:.1f} bad={r['bad_small']}")
            if sc > best_score:
                best, best_score = cand, sc
            if r["pass"]:
                row["status"] = "ai_verified"
                break
        if row["status"] == "ai_verified":
            if best != final:
                shutil.copy(best, final)
        elif best is not None and a.fallback == "best":
            if best != final:
                shutil.copy(best, final)
            row["status"] = "needs_review"
        else:
            # exact-text fallback: code composite on the blank photo
            od = a.out_dir
            if od:
                subprocess.run([sys.executable, str(PIPE / "04_model_mockup.py"), a.spec_json, "--out-dir", od,
                                "--photo", f"{cid}={blank}"], check=False)
            code = sorted(glob.glob(str(d / f"{cid}_model_code_*.png")))
            row["status"] = "code_fallback" if code else "failed"
            row["fallback_file"] = Path(code[0]).name if code else None
        print(f"    => {row['status']}")
        report.append(row)

    (d / "model_qa_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    ok = sum(1 for r in report if r["status"] == "ai_verified")
    print(f"[DONE] {ok}/{len(report)} verified by OCR; report -> {d / 'model_qa_report.json'}")


if __name__ == "__main__":
    main()
