#!/usr/bin/env python3
"""EvoEarner — a self-evolving money-learning organism.

One command runs the whole loop:
  learn from people -> multi-AI debate review -> forge audited skills ->
  apply to real money tasks -> four-state ledger -> evolve rules.
Human gate: card binding / payment / real-name ID / publishing always stop
for the owner. Everything else runs autonomously. Stdlib only.
"""
import argparse, hashlib, json, os, re, sys, urllib.request
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import agent as L  # learning-from-people engine (connectors, shelf, verify)

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"; SKILLS = ROOT / "skills"; SKILLS.mkdir(exist_ok=True)
GATE = {"bind_card", "pay", "real_name_id", "publish_post", "send_email", "wallet_sign"}

# ---------- 2. learn from AIs: free-compute-first routing + debate ----------
class ModelRouter:
    """Free quota first, paid last. Each model = independent debater.
    On a Sprite these calls go through Sprites connectors (keys stay outside)."""
    def __init__(self, cfg):
        self.models = []
        for m in cfg.get("free_models", []):
            base, key, model = (os.getenv(m["base_env"], ""), os.getenv(m["key_env"], ""), os.getenv(m["model_env"], ""))
            if base and key and model: self.models.append((m["name"], base, key, model))
    def ask(self, name, base, key, model, prompt):
        body = json.dumps({"model": model, "messages": [{"role": "user", "content": prompt}]}).encode()
        req = urllib.request.Request(f"{base}/chat/completions", data=body,
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
        return json.loads(urllib.request.urlopen(req, timeout=60).read())["choices"][0]["message"]["content"]
    def debate(self, claim):
        """Models attack each other's judgement; rule-based critics if no keys."""
        if self.models:
            verdicts = []
            for name, base, key, model in self.models[:3]:
                try:
                    v = self.ask(name, base, key, model,
                        f"Attack this candidate lesson. Is it true, transferable, safe? One line verdict + biggest flaw.\n{claim}")
                    verdicts.append(f"{name}: {v.strip()[:200]}")
                except Exception as e:
                    verdicts.append(f"{name}: unavailable ({type(e).__name__})")
            return verdicts
        critics = [("skeptic", "证据够吗？单源经验默认降级，先找反例再信。"),
                   ("operator", "能落地吗？写成明天就能执行的动作，否则只是感想。"),
                   ("risk", "会不会踩线？绑卡/付费/实名/发布必须过人类闸门。")]
        return [f"{n}（规则评审，无key降级）: {v}" for n, v in critics]

# ---------- 3. experience -> audited reusable skills ----------
DANGEROUS = ["os.system", "subprocess", "eval(", "exec(", "requests.post", "urllib.request.urlopen",
             "api_key", "password", "seed phrase", "private key", "rm -rf", "curl "]
def audit_skill(text):
    hits = [d for d in DANGEROUS if d in text.lower()]
    return {"safe": not hits, "flags": hits, "checked_at": datetime.now().isoformat(timespec="seconds")}

def forge_skills(shelf):
    forged = []
    for lesson in shelf:
        if lesson.status not in ("approved", "merged") or lesson.confidence < 0.45: continue
        slug = re.sub(r"[^a-z0-9]+", "-", lesson.topic.lower()).strip("-") or "lesson"
        name = f"learned-{slug}-{lesson.id}"
        path = SKILLS / name; path.mkdir(exist_ok=True)
        body = (f"---\nname: {name}\ndescription: {lesson.claim[:120]}\nsource: {lesson.sources[0]}\n"
                f"grade: {lesson.grade} confidence: {lesson.confidence}\n---\n\n# {lesson.topic}\n\n"
                f"Rule: {lesson.claim}\n\nEvidence: {', '.join(lesson.evidence) or 'n/a'}\n"
                f"Counter-checks: {', '.join(lesson.counter)}\n\n"
                "Apply before acting. Stop at the human gate for card/payment/ID/publishing.\n")
        audit = audit_skill(body)
        (path / "SKILL.md").write_text(body)
        (path / "audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=1))
        if audit["safe"]: forged.append(name)
    return forged

# ---------- 4. apply to money tasks + four-state ledger ----------
def load_ledger():
    f = DATA / "ledger.json"
    return json.loads(f.read_text()) if f.exists() else {"submitted": [], "pending_review": [], "withdrawable": [], "received": []}

def save_ledger(led): (DATA / "ledger.json").write_text(json.dumps(led, ensure_ascii=False, indent=1))

def evaluate_opportunity(opp, skills):
    """Feasibility gate learned from experience: eligibility, payout, cost, gate."""
    checks = {"official_source": bool(opp.get("official")), "payout_known": bool(opp.get("payout")),
              "zero_cost": opp.get("cost", 0) == 0, "eligible": opp.get("eligible", True)}
    gate = [a for a in opp.get("actions", []) if a in GATE]
    score = sum(checks.values()) * 25 - (30 if gate else 0)
    verdict = "GO-自主执行" if score >= 75 and not gate else "STOP-等主人批准" if gate else "SKIP-不值得"
    return {"name": opp["name"], "score": score, "checks": checks, "gate": gate, "verdict": verdict,
            "skills_applied": skills[:3]}

DEMO_OPPS = [
    {"name": "Design contest (logo, free, prize known)", "official": True, "payout": "bank", "cost": 0,
     "eligible": True, "actions": ["draft", "send_email"]},
    {"name": "Free GPU quota (real-name required)", "official": True, "payout": "compute", "cost": 0,
     "eligible": True, "actions": ["register", "real_name_id"]},
    {"name": "Mystery bounty (no payout info)", "official": False, "payout": "", "cost": 0,
     "eligible": True, "actions": ["draft"]},
    {"name": "Naming contest (free, email submit)", "official": True, "payout": "paypal", "cost": 0,
     "eligible": True, "actions": ["draft"]},
]

# ---------- 5/6. human gate + self-evolution ----------
def evolve(shelf, debate_notes):
    """Abstract mistakes into general rules; retire stale candidates."""
    rules_file = ROOT / "EVOLUTION.md"
    existing = rules_file.read_text() if rules_file.exists() else "# Evolution Log\n\nMistake -> root cause -> general rule.\n"
    new_rules = []
    low = [l for l in shelf if l.status == "candidate" and l.confidence < 0.45]
    if low:
        rule = "- 单源/低证据经验只进候选架不进流程；先反证核验再批准。（由低可信候选复盘抽象）"
        if rule not in existing: new_rules.append(rule)
    if new_rules:
        rules_file.write_text(existing + "\n" + "\n".join(new_rules) + "\n")
    return new_rules

def run(demo=False):
    cfg = json.loads((ROOT / "config.json").read_text())
    print("=== 1. 向人学 Learn from people ===")
    brief = L.run_once(cfg, demo=demo)
    print(brief)
    shelf = L.load_shelf()
    print("\n=== 2. 向AI学 Multi-AI debate (free compute first) ===")
    router = ModelRouter(cfg)
    print(f"可用模型: {[m[0] for m in router.models] or '无key，规则评审降级'}")
    debate_notes = {}
    for lesson in [l for l in shelf if l.status == "candidate"][:3]:
        verdicts = router.debate(lesson.claim)
        debate_notes[lesson.id] = verdicts
        print(f"\n候选: {lesson.claim[:80]}")
        for v in verdicts: print(f"  - {v}")
        # demo: auto-approve only high-confidence, evidence-backed lessons.
        # In production this is the owner's tap; the gate is never skipped silently.
        if demo and lesson.confidence >= 0.45 and lesson.evidence:
            lesson.status = "approved"; print("  -> demo自动批准（高可信+有证据）；真实运行等主人批准")
    L.save_shelf(shelf); merged = L.merge_approved(shelf); L.save_shelf(shelf)
    print(f"\n并入流程: {merged}")
    print("\n=== 3. 学完变技能 Forge audited skills ===")
    forged = forge_skills(shelf)
    print(f"沉淀技能: {forged or '暂无（无已批准经验）'}（每件装前审计，见 skills/*/audit.json）")
    print("\n=== 4. 学以致用赚钱 Apply + four-state ledger ===")
    led = load_ledger()
    for opp in DEMO_OPPS:
        r = evaluate_opportunity(opp, forged)
        print(f"- {r['name']}: {r['verdict']} score={r['score']} gate={r['gate'] or '无'}")
        if r["verdict"].startswith("GO") and opp["name"] not in [x["name"] for x in led["submitted"]]:
            led["submitted"].append({"name": opp["name"], "at": datetime.now().isoformat(timespec="seconds"),
                                     "note": "demo执行（真实运行在此处真实投稿）"})
    save_ledger(led)
    print(f"四状态记账（绝不相加）: 已提交{len(led['submitted'])} / 待审核{len(led['pending_review'])} / "
          f"可提现{len(led['withdrawable'])} / 已到账{len(led['received'])}")
    print("\n=== 5. 人类闸门 Human gate ===")
    print("绑卡/付费/实名/发布/发邮件/钱包签名 -> 一律停下等主人；其余自主。")
    print("\n=== 6. 自我进化 Evolve ===")
    print(f"新抽象规则: {evolve(shelf, debate_notes) or '本轮无'}；候选架 {len([l for l in shelf if l.status=='candidate'])} 条待批准")
    print("\n闭环完成：学习→评审→沉淀技能→执行任务→记账→进化")

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--demo", action="store_true")
    ap.add_argument("--serve", action="store_true")
    a = ap.parse_args()
    if a.serve: L.serve(int(os.getenv("PORT", "8080")))
    else: run(demo=a.demo)
