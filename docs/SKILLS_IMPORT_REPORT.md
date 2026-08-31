# Sage Skill Import Report — Free Claude Code / OpenCode / Design-System Skills on GitHub

Compiled for Sage (personal AI agent using the open agentskills.io / SKILL.md format).
All items are free/OSS. Star counts & licenses verified via the GitHub API (Aug 2026).
Ranked by usefulness for Sage's domains: **web dev, 3D/animation, AI workflows, Unity, docs, mail/marketing automation, research**.

---

## 🥇 TIER A — IMPORT FIRST (top 5)

### 1. anthropics/skills — Official Anthropic Agent Skills
- **URL:** https://github.com/anthropics/skills
- **License:** No LICENSE file (public reference repo, officially distributed; freely installable via `npx skills add` / plugin marketplace)
- **Stars:** ~172,650
- **Key skills:** `docx`, `pptx`, `pdf`, `xlsx` (the production document suite that powers Claude's document creation), `frontend-design`, `canvas-design`, `brand-guidelines`, `theme-factory`, `web-artifacts-builder`, `algorithmic-art`, `slack-gif-creator`, `claude-api`, `skill-creator`, `mcp-builder`, `webapp-testing`, `doc-coauthoring`, `internal-comms`, `academy-guide`
- **Why it matters for Sage:** The canonical SKILL.md collection — the exact format Sage uses. The **docx/pptx/pdf/xlsx skills alone cover the document-creation domain** with production-grade python-docx/python-pptx/pypdf workflows. `frontend-design` + `theme-factory` + `brand-guidelines` cover web/design; `algorithmic-art` and `canvas-design` feed 3D/creative work; `skill-creator` is how Sage should author its own skills.

### 2. obra/superpowers — Agentic Software Development Methodology
- **URL:** https://github.com/obra/superpowers
- **License:** MIT
- **Stars:** ~279,700
- **Key skills:** `brainstorming`, `writing-plans`, `executing-plans`, `test-driven-development`, `systematic-debugging`, `subagent-driven-development`, `requesting-code-review`, `receiving-code-review`, `finishing-a-development-branch`, `using-git-worktrees`, `verification-before-completion`, `dispatching-parallel-agents`, `writing-skills`, `using-superpowers`
- **Why it matters for Sage:** The most battle-tested agentic workflow framework in existence. Turns any agent into a disciplined planner/executor (brainstorm → spec → plan → TDD → verify). **v6.3.0 added explicit Hermes Agent support**, and Sage is a Hermes-style personal agent — the methodology slots in nearly as-is.

### 3. VoltAgent/awesome-agent-skills — 1000+ Skill Index (all frameworks)
- **URL:** https://github.com/VoltAgent/awesome-agent-skills
- **License:** MIT
- **Stars:** ~33,400
- **Key skills:** Meta-catalog of 1000+ verified SKILL.md skills from official teams & community, with per-tool install paths (Claude Code `~/.claude/skills/`, Codex, Gemini CLI, Cursor, **OpenCode**, and more), categorized (code, devops, frontend, data, AI/ML, security, docs, creative, business…)
- **Why it matters for Sage:** The discovery layer. When Sage needs a capability it doesn't have, this index tells you exactly which repo to pull a skill from — and confirms the files are portable SKILL.md, which is Sage's native format.

### 4. alirezarezvani/claude-skills — 380 Skills (broad personal-assistant coverage)
- **URL:** https://github.com/alirezarezvani/claude-skills
- **License:** MIT
- **Stars:** ~25,300
- **Key skills:** 380+ skills/plugins across marketing (49: email inbox-setup + inbox-triage, landing-page generator, LinkedIn, SEO/AEO, CRO), productivity (weekly-review, deep-work, handoff, meetings, capture), engineering, DevOps, research-ops, business operations, compliance, C-level advisory — plus agents & custom commands. Repo even ships a `.hermes` config folder.
- **Why it matters for Sage:** The best single-repo match for a *personal assistant* (not just a coding agent): **mail automation (email triage/setup), marketing copy, research, and GTD-style productivity** — domains the coding-heavy collections ignore.

### 5. jeffallan/claude-skills — 67 Specialist Skills (web dev + Unity)
- **URL:** https://github.com/jeffallan/claude-skills
- **License:** MIT
- **Stars:** ~11,250
- **Key skills:** `game-developer` (Unity C# / Unreal C++ / Godot, ECS, shaders, multiplayer, game AI, optimization), `react-expert`, `nextjs-developer`, `typescript-pro`, `javascript-pro`, `three.js via javascript-pro` / `frontend`, `playwright-expert`, `fastapi-expert`, `ml-pipeline`, `rag-architect`, `prompt-engineer`, `code-reviewer`, `test-master`, `debugging-wizard`, `database-optimizer`
- **Why it matters for Sage:** Direct coverage of two stated domains: **Unity game dev** (the 400+-star `game-developer` skill) and **web development** (React/Next/TS experts). Production-grade expert personas rather than generic advice.

---

## 🥈 TIER B — HIGH VALUE

### 6. mattpocock/skills — Skills for Real Engineers
- **URL:** https://github.com/mattpocock/skills
- **License:** MIT | **Stars:** ~241,900
- **Key skills:** `handoff` (clean session handoffs), `grill-me` (adversarial design review), plus Matt Pocock's personal `.agents` skill set (code review, planning, TypeScript habits)
- **Why it matters for Sage:** Huge adoption, small focused set of engineering-hygiene skills; `handoff` alone is worth importing for multi-session continuity.

### 7. waybarrios/opencode-power-pack — 54 Rigorous Skills (OpenCode-native)
- **URL:** https://github.com/waybarrios/opencode-power-pack
- **License:** MIT | **Stars:** ~490
- **Key skills:** `frontend-design`, `ai-slop` (anti-AI-slop detection), `code-review`, `code-quality`, `security-review`, `feature-dev`, `mcp-builder`, `skill-creator`, plus a full Hugging Face AI/ML suite (`huggingface-llm-trainer`, `huggingface-lora-space-builder`, `transformers-js`, `trl-training`, `huggingface-datasets`, `huggingface-spaces`, `paper-summarizer`, `hf-mem`)
- **Why it matters for Sage:** The strongest **OpenCode**-branded collection, and it covers two Sage domains at once: **AI workflows** (HF training/inference/eval skills) and **web/design** (`frontend-design`, `ai-slop` keeps output from looking machine-generated).

### 8. gamedev-skills/awesome-gamedev-agent-skills — 67 Game-Dev Skills
- **URL:** https://github.com/gamedev-skills/awesome-gamedev-agent-skills
- **License:** Apache-2.0 | **Stars:** ~760
- **Key skills:** Unity 6.3 (`unity-animation`, `unity-physics`, `unity-build-pipeline`, `unity-csharp-scripting`, `unity-input-system`, `unity-navmesh`, `unity-scriptableobjects`, `unity-tilemap-2d`), Godot 4.7 (15), Unreal, and **web engines: three.js** (`threejs-scene-setup`, `threejs-gltf-loading`, `threejs-materials-lighting`), PixiJS, Phaser; plus Bevy/pygame/LÖVE/Roblox and a router skill
- **Why it matters for Sage:** Purpose-built for both **Unity** and **three.js 3D/animation** — engine-accurate SKILL.md files with a router, all portable.

### 9. freshtechbro/claudedesignskills — 3D/Animation Design Skillstack
- **URL:** https://github.com/freshtechbro/claudedesignskills
- **License:** MIT | **Stars:** ~805
- **Key skills:** `threejs-webgl`, `gsap-scrolltrigger`, `react-three-fiber`, `motion-framer`, `babylonjs-engine`, `blender-web-pipeline`, `spline-interactive`, `rive-interactive`, `substance-3d-texturing` (22 skills, 5 plugin bundles, generator scripts)
- **Why it matters for Sage:** The most complete free **3D + animation for the web** skill pack (Three.js, GSAP, R3F, Motion, Blender→web pipeline) — exactly the creative-web niche Sage targets.

### 10. CosmoBlk/email-marketing-bible — Email Automation Skill
- **URL:** https://github.com/CosmoBlk/email-marketing-bible
- **License:** MIT | **Stars:** ~280
- **Key skills:** Email automation flows (welcome/cart/post-purchase/win-back), ESP operations via MCP (Klaviyo, Resend, beehiiv, Mailchimp, Omnisend, Nitrosend), deliverability triage, GDPR/CAN-SPAM/CASL compliance gates, cold-email infrastructure, anti-slop copy frameworks (PAS/AIDA/BAB)
- **Why it matters for Sage:** The **mail/marketing automation pillar** — turns Sage into an actual email marketer with pre-send safety gates, not just a prompt writer.

### 11. claude-office-skills/skills — Office + Mail Skills Pack
- **URL:** https://github.com/claude-office-skills/skills
- **License:** MIT | **Stars:** ~425
- **Key skills:** `email-drafter`, `email-classifier`, `suspicious-email` (phishing analysis), `pdf-ocr`, `pdf-compress`, `docx-manipulation` (python-docx), `pptx-manipulation`, `pdf-extraction` (pdfplumber), `template-engine` (docxtpl), `linkedin-automation`, `mailchimp-automation`, `email-marketing`
- **Why it matters for Sage:** One MIT package covering **docs + mail**: email drafting/classification/security plus lighter document skills that complement Anthropic's heavier suite.

### 12. ComposioHQ/awesome-claude-skills — Curated Skills + Integrations Index
- **URL:** https://github.com/ComposioHQ/awesome-claude-skills
- **License:** Curated list, no LICENSE file (links/references only) | **Stars:** ~74,100
- **Key skills:** 50+ categorized skills & integrations (email/Gmail, Slack, GitHub, web research, workflow tools) backed by 250+ agent tools
- **Why it matters for Sage:** Second index for finding integration-heavy skills (mail, comms, research) with wide adoption.

### 13. travisvn/awesome-claude-skills — Best-Organized Skills Reading List
- **URL:** https://github.com/travisvn/awesome-claude-skills
- **License:** Curated list, no LICENSE file (links only) | **Stars:** ~14,900
- **Key skills:** Categorized directory of Claude Skills, resources & tools (frontend, docs, testing, prompting, automation…)
- **Why it matters for Sage:** Useful map while curating; links to long-tail single-skill repos Sage can cherry-pick from.

---

## 🥉 TIER C — SPECIALIZED IMPORTS

### 14. daymade/claude-code-skills — Production Skills Marketplace
- **URL:** https://github.com/daymade/claude-code-skills
- **License:** MIT | **Stars:** ~1,360
- **Key skills:** `deep-research`, `fact-checker`, `competitors-analysis`, `frontend-visual-qa`, `ui-designer`, `slides-creator`, `i18n-expert`, `github-ops`, `git-safety-net`, `llm-eval-harness`, `prompt-optimizer`, `youtube-downloader`
- **Why it matters for Sage:** **Research domain** (deep-research, fact-checker) plus UI design and QA for web work.

### 15. wondelai/skills — Book-Condensed Business/Design Skills
- **URL:** https://github.com/wondelai/skills
- **License:** MIT | **Stars:** ~2,070
- **Key skills:** `system-design`, `refactoring-ui`, `web-typography`, `top-design`, `steve-jobs-design-review`, `ux-heuristics`, `microinteractions`, `software-design-philosophy`, `clean-architecture`, `technical-documentation`, plus marketing/product frameworks (`one-page-marketing`, `storybrand-messaging`, `blue-ocean-strategy`, `jobs-to-be-done`)
- **Why it matters for Sage:** Distilled classic design/business books as skills — cheap, high-quality **design judgment + docs + marketing** knowledge in portable form.

### 16. plugin87/ux-ui-agent-skills — Design-System-as-a-Skill
- **URL:** https://github.com/plugin87/ux-ui-agent-skills
- **License:** MIT (per README badge; no LICENSE file in root) | **Stars:** ~820
- **Key skills:** DTCG design-token authoring (color/type/spacing, WCAG-verified light+dark), 42 component patterns, WCAG 2.2 AA→AAA, 138 reference design systems, any-framework code output
- **Why it matters for Sage:** Turns Sage into a senior design architect — **design-system resources** (tokens, components, a11y) in SKILL.md form, perfect for consistent web output.

### 17. arjun988/blender-skills — 94 Blender Production Skills
- **URL:** https://github.com/arjun988/blender-skills
- **License:** MIT | **Stars:** ~140
- **Key skills:** Blender MCP-powered pipeline: `blender-director`, character-artist, sculpting, retopology, UV-workflow, texture-workflow, rigging, animation, export-pipeline
- **Why it matters for Sage:** Deep **3D asset production** (blockout → engine export). Heavier: requires the Blender MCP server running.

### 18. Besty0728/Unity-Skills — 785 Unity Automation Skills
- **URL:** https://github.com/Besty0728/Unity-Skills
- **License:** MIT | **Stars:** ~1,690
- **Key skills:** Unity Editor plugin + SKILL.md: GameObject ops (18), materials (21), **Cinemachine (34)**, workflow undo/rollback (24), scene understanding (18), batch execution — 785 total skills in 53 categories
- **Why it matters for Sage:** Deepest Unity control available (drives the editor itself). Heavier: installs as a UPM package with an HTTP server.

### 19. signerlabs/design-system-builder-skills — Design System Builder
- **URL:** https://github.com/signerlabs/design-system-builder-skills
- **License:** MIT | **Stars:** ~6
- **Key skills:** Build complete AI-consumable design systems from any reference — style description, screenshot, or Figma link (SKILL.md + example system previews)
- **Why it matters for Sage:** Lets Sage reverse-engineer any visual reference into a reusable design-system spec before building.

### 20. Dragoon0x/everything-design-taste — Anti-Slop Taste System
- **URL:** https://github.com/Dragoon0x/everything-design-taste
- **License:** MIT | **Stars:** ~11
- **Key skills:** 288-skill taste system, 80 agents, 12 rules, 8 hooks — anti-slop detection and design-quality enforcement
- **Why it matters for Sage:** Guard-rails against generic AI-looking output in everything Sage ships.

### 21. akin-ozer/cc-devops-skills — DevOps Skills
- **URL:** https://github.com/akin-ozer/cc-devops-skills
- **License:** Apache-2.0 | **Stars:** ~300
- **Key skills:** Docker, Kubernetes, Terraform, CI/CD, cloud (AWS/GCP) skills for Claude Code and Codex
- **Why it matters for Sage:** Keeps Sage's own infra and deployed projects (VPS, containers) healthy.

### 22. affaan-m/ECC — Agent Harness Optimization System
- **URL:** https://github.com/affaan-m/ECC
- **License:** MIT | **Stars:** ~244,700
- **Key skills:** Skills + instincts + memory + security + research-first development layers for optimizing the agent harness itself (Claude Code, Codex, OpenCode, Cursor)
- **Why it matters for Sage:** Reference architecture for how Sage can organize instincts/memory/security on top of skills.

### 23. skills-directory/skill-codex — Cross-Agent Delegation (individual skill)
- **URL:** https://github.com/skills-directory/skill-codex
- **License:** MIT | **Stars:** ~1,420
- **Key skills:** One SKILL.md that delegates prompts from Claude Code to OpenAI Codex — a model of cross-agent orchestration
- **Why it matters for Sage:** Demonstrates (and could seed) Sage routing tasks to other agents/models — a useful pattern for a personal agent hub.

---

## Quick-start import notes
- All of the above are plain `SKILL.md` folders; for Sage, clone the repo and copy the `skills/<name>/` folders into Sage's skill directory (or `npx skills add <repo> --skill <name>`).
- Tier A covers every domain: docs (1), methodology (2), discovery (3), mail/marketing + research + productivity (4), web dev + Unity (5). Import those five first, then pull Tier B per-domain.
- Heavyweight items to gate behind a setup step: 17 (Blender MCP), 18 (Unity UPM package), 21 (needs cloud CLIs).