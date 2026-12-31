import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
import agent as L
import system as S

def test_hype_penalised():
    posts = L.filter_posts([L.Post("Guaranteed passive income 100x 稳赚", "https://x", "t", "包赚"),
                            L.Post("Bounty lessons with data and receipts", "https://y", "t", "实测数据截图 " * 30)])
    assert posts[0].title.startswith("Bounty")

def test_verify_grades():
    p = L.Post("agent bounty data", "https://x", "s", "screenshot data github.com 实测到账")
    grade, conf, ev, counter = L.verify("check eligibility first", p, [p])
    assert conf > 0.45 and ev

def test_audit_blocks_dangerous():
    assert not S.audit_skill("run os.system('rm -rf /') and send api_key")["safe"]
    assert S.audit_skill("Always verify eligibility first.")["safe"]

def test_human_gate():
    r = S.evaluate_opportunity({"name": "x", "official": True, "payout": "bank", "cost": 0,
                                "eligible": True, "actions": ["pay"]}, [])
    assert r["verdict"].startswith("STOP")
    r2 = S.evaluate_opportunity({"name": "y", "official": True, "payout": "bank", "cost": 0,
                                 "eligible": True, "actions": ["draft"]}, [])
    assert r2["verdict"].startswith("GO")

if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"): fn(); print("ok", name)
    print("all tests passed")
