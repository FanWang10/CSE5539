"""Retry the arXiv IDs that failed on rate limiting, slowly, one at a time.

The first pass fired 26 requests back to back and 11 came back 429. arXiv's API asks for ~3 seconds
between requests but throttles harder than that in bursts, so this retries only the failures with a
longer gap and reports which are still outstanding rather than pretending the cache is complete.
"""
from __future__ import annotations

import json
import re
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "docs" / "_refs_cache.json"
cache = json.loads(CACHE.read_text(encoding="utf-8"))
missing = sorted(k for k, v in cache.items() if not v.get("title"))
print(f"retrying {len(missing)} ids with a 12s gap\n")

for i, aid in enumerate(missing, 1):
    for attempt in (1, 2):
        try:
            req = urllib.request.Request(
                f"http://export.arxiv.org/api/query?id_list={aid}",
                headers={"User-Agent": "cse5539-project/1.0 (academic use)"})
            with urllib.request.urlopen(req, timeout=45) as r:
                body = r.read().decode("utf-8", "replace")
            title = re.search(r"<entry>.*?<title>(.*?)</title>", body, re.S)
            authors = re.findall(r"<author>\s*<name>(.*?)</name>", body, re.S)
            year = re.search(r"<published>(\d{4})", body)
            cache[aid] = dict(title=" ".join(title.group(1).split()) if title else "",
                              authors=[a.strip() for a in authors[:4]],
                              n_authors=len(authors),
                              year=year.group(1) if year else "")
            print(f"  [{i}/{len(missing)}] {aid}: {cache[aid]['title'][:72]}")
            break
        except Exception as exc:
            if attempt == 2:
                cache[aid] = dict(title="", authors=[], n_authors=0, year="",
                                  error=str(exc)[:90])
                print(f"  [{i}/{len(missing)}] {aid}: STILL FAILED {str(exc)[:60]}")
            else:
                time.sleep(20)
    time.sleep(12)

CACHE.write_text(json.dumps(cache, indent=1, ensure_ascii=False), encoding="utf-8")
still = [k for k, v in cache.items() if not v.get("title")]
print(f"\nresolved now: {sum(1 for v in cache.values() if v.get('title'))}/{len(cache)}")
if still:
    print(f"still unresolved ({len(still)}): {', '.join(sorted(still))}")
