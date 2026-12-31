#!/usr/bin/env python3
"""LearnLoop — a self-evolving personal agent that learns from people.

Pipeline (the learning loop, not a news scanner):
  scan many posts -> filter -> deep-read the useful few -> extract candidate
  lessons -> grade truth / run counter-evidence checks -> candidate shelf ->
  human approval gate -> merge into playbook -> review & retire stale lessons.

Stdlib only. Optional LLM via an OpenAI-compatible endpoint (free tiers work);
without a key the rule-based extractor runs fine.
"""
import argparse, hashlib, html, json, os, re, sys, time, urllib.request, urllib.parse
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"; DATA.mkdir(exist_ok=True)
UA = {"User-Agent": "LearnLoop/1.0 (personal learning agent)"}

TOPICS = {  # usefulness signals: what my human actually cares about
    "赚钱实证": ["bounty", "prize", "contest", "earn", "revenue", "赏金", "征集", "奖金", "到账", "变现"],
    "AI工具": ["agent", "llm", "mcp", "skill", "prompt", "模型", "智能体", "技能"],
    "方法论": ["how i", "lessons", "workflow", "playbook", "复盘", "方法", "经验", "避坑"],
    "财经量化": ["quant", "trading", "backtest", "量化", "回测", "游资"],
    "防骗核验": ["scam", "verify", "fake", "骗", "核验", "真伪"],
}
HYPE = ["guaranteed", "passive income", "100x", "稳赚", "躺赚", "日入过万", "包赚"]
EVIDENCE = ["receipt", "screenshot", "data", "benchmark", "open source", "github.com",
            "实测", "数据", "截图", "到账", "开源", "复现"]

@dataclass
class Post:
    title: str; url: str; source: str; text: str = ""; score: float = 0.0; topics: list = field(default_factory=list)

@dataclass
class Lesson:
    id: str; claim: str; topic: str; sources: list; grade: str; confidence: float
    status: str = "candidate"  # candidate -> approved -> merged / retired
    created: str = ""; evidence: list = field(default_factory=list); counter: list = field(default_factory=list)

# ---------- connectors (at least one required by Hack-mas; we ship three) ----------
class RSSConnector:
    """Connector 1: public RSS/Atom feeds (forums, blogs, communities)."""
    name = "rss"
    def fetch(self, url, limit=50):
        raw = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20).read()
        root = ET.fromstring(raw); posts = []
        for item in root.iter():
            if item.tag.endswith(("item", "entry")):
                t = {c.tag.split("}")[-1]: (c.text or "") for c in item}
                link = t.get("link", "")
                if not link:
                    for c in item:
                        if c.tag.endswith("link") and c.get("href"): link = c.get("href")
                posts.append(Post(html.unescape(t.get("title", "")).strip(), link.strip(),
                                  f"rss:{urllib.parse.urlparse(url).netloc}",
                                  re.sub("<[^>]+>", " ", html.unescape(t.get("description", t.get("summary", ""))))[:2000]))
                if len(posts) >= limit: break
        return posts

class HackerNewsConnector:
    """Connector 2: HN Algolia public API — learn from builders' discussions."""
    name = "hackernews"
    def fetch(self, query, limit=30):
        q = urllib.parse.urlencode({"query": query, "tags": "story", "hitsPerPage": limit})
        data = json.loads(urllib.request.urlopen(
            urllib.request.Request(f"https://hn.algolia.com/api/v1/search?{q}", headers=UA), timeout=20).read())
        return [Post(h.get("title") or "", h.get("url") or f"https://news.ycombinator.com/item?id={h['objectID']}",
                     "hackernews", h.get("story_text") or "") for h in data.get("hits", []) if h.get("title")]

class GitHubConnector:
    """Connector 3: GitHub public search API — learn from repos/issues.
    On a Sprite this is the Sprites-connector slot: the token stays outside
    the Sprite and calls are proxied; locally GITHUB_TOKEN is optional."""
    name = "github"
    def fetch(self, query, limit=20):
        q = urllib.parse.urlencode({"q": query, "sort": "stars", "per_page": limit})
        headers = dict(UA, Accept="application/vnd.github+json")
        if os.getenv("GITHUB_TOKEN"): headers["Authorization"] = f"Bearer {os.getenv('GITHUB_TOKEN')}"
        data = json.loads(urllib.request.urlopen(
            urllib.request.Request(f"https://api.github.com/search/repositories?{q}", headers=headers), timeout=20).read())
        return [Post(r["full_name"], r["html_url"], "github", r.get("description") or "")
                for r in data.get("items", [])]

class LLMConnector:
    """Optional: OpenAI-compatible chat endpoint (free tiers OK). On a Sprite,
    route this through a Sprites connector so the key never enters the box."""
    def __init__(self):
        self.base = os.getenv("LLM_BASE_URL", ""); self.key = os.getenv("LLM_API_KEY", "")
        self.model = os.getenv("LLM_MODEL", "")
    @property
    def enabled(self): return bool(self.base and self.key and self.model)
    def extract(self, post):
        body = json.dumps({"model": self.model, "messages": [
            {"role": "system", "content": "Extract ONE transferable lesson as a single imperative sentence. No hype."},
            {"role": "user", "content": f"{post.title}\n{post.text[:1500]}"}]}).encode()
        req = urllib.request.Request(f"{self.base}/chat/completions", data=body,
            headers=dict(UA, Authorization=f"Bearer {self.key}", **{"Content-Type": "application/json"}))
        return json.loads(urllib.request.urlopen(req, timeout=60).read())["choices"][0]["message"]["content"].strip()

# ---------- learning loop stages ----------
def scan(cfg):
    posts, errors = [], []
    rss, hn, gh = RSSConnector(), HackerNewsConnector(), GitHubConnector()
    for url in cfg.get("rss", []):
        try: posts += rss.fetch(url)
        except Exception as e: errors.append(f"rss {url}: {e}")
    for q in cfg.get("hackernews_queries", []):
        try: posts += hn.fetch(q)
        except Exception as e: errors.append(f"hn {q}: {e}")
    for q in cfg.get("github_queries", []):
        try: posts += gh.fetch(q)
        except Exception as e: errors.append(f"github {q}: {e}")
    seen, uniq = set(), []
    for p in posts:
        k = hashlib.sha1((p.url or p.title).encode()).hexdigest()
        if k not in seen and p.title: seen.add(k); uniq.append(p)
    return uniq, errors

def filter_posts(posts):
    for p in posts:
        text = f"{p.title} {p.text}".lower(); s = 0.0
        for topic, words in TOPICS.items():
            hits = sum(w in text for w in words)
            if hits: p.topics.append(topic); s += hits * 2
        s += sum(w in text for w in EVIDENCE) * 1.5
        s -= sum(w in text for w in HYPE) * 4          # hype penalty: learn, don't chase
        if len(p.text) > 300: s += 1                    # substance over headlines
        p.score = round(s, 1)
    return sorted([p for p in posts if p.score > 0], key=lambda p: -p.score)

def deep_read(post):
    """Fetch full text of the few posts worth reading (not everything)."""
    if len(post.text) > 800 or not post.url.startswith("http"): return post
    try:
        raw = urllib.request.urlopen(urllib.request.Request(post.url, headers=UA), timeout=15).read().decode("utf-8", "ignore")
        raw = re.sub(r"(?is)<(script|style).*?</\1>", " ", raw)
        post.text = html.unescape(re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", raw)))[:6000]
    except Exception:
        pass
    return post

def extract_lesson(post, llm):
    if llm.enabled:
        try: return llm.extract(post)
        except Exception: pass
    # rule-based fallback: most imperative/evidence-bearing sentence
    sents = [s.strip() for s in re.split(r"(?<=[.!?。！？])\s+", post.text) if 30 < len(s) < 220]
    ranked = sorted(sents, key=lambda s: -sum(w in s.lower() for w in
                    ["should", "always", "never", "first", "because", "先", "不要", "必须", "因为"]))
    return ranked[0] if ranked else f"Study: {post.title}"

def verify(claim, post, all_posts):
    """Truth grading + counter-evidence pass. Independent sources, not pages."""
    text = f"{post.title} {post.text}".lower()
    ev = [w for w in EVIDENCE if w in text]
    counter = [w for w in HYPE if w in text]
    corroborating = [p.source for p in all_posts if p is not post and
                     len(set(p.title.lower().split()) & set(post.title.lower().split())) >= 4]
    conf = 0.35 + 0.12 * len(ev) + 0.15 * len(set(corroborating)) - 0.2 * len(counter)
    conf = max(0.05, min(0.95, round(conf, 2)))
    grade = "A-可信" if conf >= 0.7 else "B-待核" if conf >= 0.45 else "C-存疑"
    return grade, conf, ev, counter + ([f"独立佐证:{s}" for s in set(corroborating)] if corroborating else ["无独立佐证"])

def load_shelf():
    f = DATA / "shelf.json"
    return [Lesson(**x) for x in json.loads(f.read_text())] if f.exists() else []

def save_shelf(shelf):
    (DATA / "shelf.json").write_text(json.dumps([asdict(x) for x in shelf], ensure_ascii=False, indent=1))

def review(shelf):
    """Evolution step: retire stale/low-confidence candidates, promote approved."""
    notes = []
    for l in shelf:
        if l.status == "candidate" and l.confidence < 0.3:
            l.status = "retired"; notes.append(f"淘汰低可信候选：{l.claim[:40]}")
    return notes

def merge_approved(shelf):
    approved = [l for l in shelf if l.status == "approved"]
    if not approved: return []
    playbook = ROOT / "PLAYBOOK.md"
    lines = [playbook.read_text()] if playbook.exists() else ["# Learned Playbook\n\nLessons my agent learned from people, verified, and my human approved.\n"]
    for l in approved:
        lines.append(f"\n- [{l.topic}] {l.claim}  （{l.grade}，来源：{', '.join(l.sources)}）")
        l.status = "merged"
    playbook.write_text("\n".join(lines))
    return [l.claim for l in approved]

def run_once(cfg, demo=False):
    if demo:
        posts = [Post(**p) for p in json.loads((ROOT / "data" / "demo_corpus.json").read_text())]
        errors = []
    else:
        posts, errors = scan(cfg)
    scanned = len(posts)
    ranked = filter_posts(posts)
    deep = [deep_read(p) for p in ranked[:cfg.get("deep_read_top", 8)]]
    llm = LLMConnector(); shelf = load_shelf(); known = {l.id for l in shelf}; new = []
    for p in deep:
        claim = extract_lesson(p, llm)
        lid = hashlib.sha1(claim.lower().encode()).hexdigest()[:10]
        if lid in known: continue
        grade, conf, ev, counter = verify(claim, p, posts)
        lesson = Lesson(lid, claim, p.topics[0] if p.topics else "方法论", [p.url], grade, conf,
                        created=datetime.now(timezone.utc).isoformat(), evidence=ev, counter=counter)
        shelf.append(lesson); new.append(lesson)
    notes = review(shelf); merged = merge_approved(shelf); save_shelf(shelf)
    brief = make_brief(scanned, ranked, deep, new, shelf, notes, merged, errors)
    (DATA / "brief-latest.md").write_text(brief)
    return brief

def make_brief(scanned, ranked, deep, new, shelf, notes, merged, errors):
    cand = [l for l in shelf if l.status == "candidate"]
    out = [f"# 学习简报 {datetime.now().strftime('%Y-%m-%d %H:%M')}", "",
           f"扫读 {scanned} 条 → 筛出有用 {len(ranked)} 条 → 深读 {len(deep)} 条 → 新增候选经验 {len(new)} 条",
           f"候选架共 {len(cand)} 条待批准；本轮并入流程 {len(merged)} 条。", ""]
    if new:
        out.append("## 新学到的候选经验（待批准，未进流程）")
        for l in new:
            out.append(f"- [{l.grade} 置信{l.confidence}] {l.claim}\n  来源：{l.sources[0]}；证据：{', '.join(l.evidence) or '无'}；反证/风险：{', '.join(l.counter)}")
    if notes: out += ["", "## 复盘淘汰"] + [f"- {n}" for n in notes]
    if errors: out += ["", "## 没查成的源（与查成零分开记）"] + [f"- {e}" for e in errors]
    out += ["", "批准方式：把 shelf.json 里对应条目 status 改为 approved，下一轮自动并入 PLAYBOOK.md。"]
    return "\n".join(out)

# ---------- tiny demo dashboard (ugly-sweater energy, zero deps) ----------
def serve(port=8080):
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            brief = (DATA / "brief-latest.md").read_text() if (DATA / "brief-latest.md").exists() else "No run yet. POST /run"
            body = f"""<!doctype html><meta charset=utf-8><title>LearnLoop</title>
<body style="font-family:monospace;background:#0b3d2e;color:#ffe9a8;padding:2rem">
<h1>🧶 LearnLoop — learns from people, verifies, evolves</h1>
<form method=post action=/run><button style="font-size:1.2rem">▶ Run one learning loop</button></form>
<pre style="white-space:pre-wrap;background:#06231a;padding:1rem">{html.escape(brief)}</pre></body>""".encode()
            self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.end_headers(); self.wfile.write(body)
        def do_POST(self):
            cfg = json.loads((ROOT / "config.json").read_text())
            run_once(cfg, demo=os.getenv("DEMO") == "1")
            self.send_response(303); self.send_header("Location", "/"); self.end_headers()
        def log_message(self, *a): pass
    print(f"LearnLoop dashboard on :{port}"); HTTPServer(("0.0.0.0", port), H).serve_forever()

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--demo", action="store_true")
    ap.add_argument("--serve", action="store_true"); ap.add_argument("--loop", type=int, metavar="SECONDS")
    ap.add_argument("--approve", metavar="LESSON_ID", help="human approval gate")
    a = ap.parse_args()
    cfg = json.loads((ROOT / "config.json").read_text())
    if a.approve:
        shelf = load_shelf()
        for l in shelf:
            if l.id == a.approve: l.status = "approved"; print("approved:", l.claim)
        save_shelf(shelf); print("merged:", merge_approved(shelf)); save_shelf(shelf); sys.exit()
    if a.serve: serve(int(os.getenv("PORT", "8080")))
    elif a.loop:
        while True:
            print(run_once(cfg, a.demo)); time.sleep(a.loop)
    else:
        print(run_once(cfg, a.demo))
