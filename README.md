# EvoEarner — a self-evolving money-learning organism

Built for **Fly.io Hack-mas 2026** (personal agent on a Sprite + at least one Sprites connector).

Most agents scan news. **EvoEarner learns.** It studies what people actually
do in forums and communities, argues with other AIs about whether a lesson is
true, turns verified experience into audited reusable skills, applies those
skills to real money tasks (contests, bounties, free quotas), keeps an honest
four-state ledger, and evolves its own rules from mistakes. It runs while its
human sleeps — and stops at a hard human gate for anything irreversible.

## The organism (six organs, one loop)

```mermaid
flowchart LR
  A[1. Learn from people<br/>scan thousands, filter,<br/>deep-read the useful few] --> B[2. Learn from AIs<br/>multi-model debate,<br/>free compute first]
  B --> C[3. Forge skills<br/>experience -> SKILL.md<br/>audited before install]
  C --> D[4. Earn<br/>contests / bounties / free quotas<br/>feasibility gate]
  D --> E[Four-state ledger<br/>submitted / pending /<br/>withdrawable / received]
  E --> F[6. Evolve<br/>mistakes -> general rules<br/>retire stale candidates]
  F --> A
  G{{5. Human gate<br/>card / payment / real-name ID /<br/>publishing: STOP, ask owner}} -.-> D
```

1. **Learn from people** — connectors pull public discussions (RSS forums,
   Hacker News, GitHub). It scans in bulk, filters by usefulness, deep-reads
   only the few worth reading, extracts candidate lessons, grades truth
   (A/B/C) with a counter-evidence pass: hype is penalised, independent
   corroboration counts, single-source claims stay on the candidate shelf.
2. **Learn from AIs** — several models (free-quota first: AMD / NVIDIA /
   DeepSeek-style endpoints, paid last) debate each candidate lesson and
   attack each other's judgement. No keys? Rule-based critics take over.
3. **Forge skills** — approved experience becomes a reusable `SKILL.md`,
   but only after a pre-install audit (malicious-skill defence: network
   calls, secret handling, destructive commands are flagged).
4. **Earn** — skills are applied to real opportunities through a feasibility
   gate (official source? payout known? zero cost? eligible?). Money is
   tracked in **four states that are never added together**: submitted /
   pending review / withdrawable / actually received. No inflated claims.
5. **Human gate** — binding a card, paying, real-name ID, publishing,
   sending email, wallet signing: the agent stops and asks its owner.
   Everything else is autonomous.
6. **Evolve** — errors are abstracted into general rules (`EVOLUTION.md`),
   stale low-confidence candidates are retired, memory (`data/shelf.json`,
   `PLAYBOOK.md`) compounds over time.

## Why this is not a scanner

A scanner tells you what happened. EvoEarner changes what it *does* next
time: lessons must survive counter-evidence and multi-AI debate, pass a human
approval gate, become audited skills, and prove themselves on real tasks with
an honest ledger. **It learns from people, verifies, and evolves.**

## Connectors (Hack-mas requirement)

- **RSS connector** — public forum/community feeds.
- **Hacker News connector** — Algolia public API.
- **GitHub connector** — public search API; on a Sprite this is the
  Sprites-connector slot (token stays outside the Sprite, calls proxied).
- **LLM connector** — OpenAI-compatible endpoint; on a Sprite, route via a
  Sprites connector so the API key never enters the box.

## Run it

```bash
python3 src/system.py --demo     # full loop, offline demo corpus
python3 src/system.py            # full loop, live public sources
python3 src/agent.py --demo      # learning stage only
python3 src/system.py --serve    # tiny dashboard on :8080 (Sprite demo)
python3 -m pytest tests/ -q      # or: python3 tests/test_system.py
```

Zero paid dependencies — Python 3.10+ stdlib only. Optional free LLM keys via
env (`AMD_*`, `NVIDIA_*`, `DEEPSEEK_*`, or generic `LLM_*`); without keys the
rule-based pipeline still runs end to end.

## Deploy on a Sprite

1. Create a Sprite, copy this repo in.
2. Attach a Sprites connector for GitHub and/or your LLM provider (keys stay
   outside the Sprite).
3. `PORT=8080 python3 src/system.py --serve` for the demo dashboard, or run
   `python3 src/system.py` on a schedule inside the Sprite.
4. Approve lessons from the shelf; watch `PLAYBOOK.md`, `skills/`, and the
   four-state ledger grow.

## Demo script (60 seconds)

Run `--demo`, show: 6 posts scanned → hype post penalised → lessons extracted
with truth grades → three critics debate → skills forged with audit files →
opportunities gated (one GO, two stopped at the human gate, one skipped) →
ledger stays honest (received = 0 until money actually lands).
