# Sage Brain on Real Cognition: An Implementation Report

**Goal:** Make Sage's memory behave like a human brain — encode selectively, consolidate offline, forget gracefully, recall *by kind*, and prioritize what matters. Stack targeted: Python / FastAPI / Hindsight (retain, recall, reflect, consolidate, sleep) / worker queue / shelves.

**Cognitive model → Sage mapping**

| Cognitive mechanism | Brain substrate | Sage mapping |
|---|---|---|
| Consolidation / replay | Hippocampus → neocortex replay during rest | Spaced re-extraction worker + Hindsight `consolidate` |
| Forgetting | Ebbinghaus decay; retrieval failure ≠ erasure | Retention score, decay shelves, recall re-ranking |
| Emotional salience | Amygdala modulates hippocampal storage | Arousal/valence classification → `signal` field |
| Episodic vs semantic | Hippocampal episodes → cortical gist | `memory_type` field, dual shelves, reflect-as-semanticizer |
| Sleep reprocessing | Sleep replay + memory triage | Nightly `sage_sleep` job (cron 03:00) |
| Attention / focus | Working-memory gating, goal-directed attention | Focus stack, attention weights, retain budget |

## Shared memory metadata (add to every memory)

Keep a **sidecar table** `memory_meta(memory_id, memory_type, signal, salience, valence, attention, strength, stability_hours, review_count, created_at, last_reviewed_at, next_review_at, last_recalled_at, recall_count, decayed, project, source, supersedes)`. Hindsight keeps vectors/content/embeddings; the sidecar keeps the "cognition." Index `(next_review_at)` and `(decayed, shelf)`. If Hindsight supports arbitrary metadata fields natively, mirror the same keys there.

---

## 1. Consolidation — hippocampal replay as spaced re-extraction

**Mechanism.** The hippocampus replays recent experience during sleep; repeated reactivation gradually transfers memories to neocortex (systems consolidation). Spaced, distributed re-exposure produces dramatically stronger long-term retention than massed exposure — this is the spacing effect.

**Citation.** Wilson & McNaughton, *Science* 265:676–679 (1994) — place-cell sequences replayed during sleep; Cepeda et al., *Psych. Bull.* 132:354–380 (2006) — meta-analysis: spaced re-study beats massed study at every retention interval.

**How to schedule re-extraction (spacing).**
1. On first `retain`, set `review_count=0`, `strength=0.6 (+0.4×salience)`, `next_review_at = now + 1 day`.
2. After each successful re-extraction, expand the interval (SM-2 style): `delay_days = min(90, 1.7^review_count × base)` where `base = 1` for episodic, `7` for semantic (stable facts need less rehearsal); multiply by `(1 + salience)` (important things are rehearsed more, as in humans); add **±20% jitter** so due memories don't all pile onto one night.
3. Daily `consolidation_worker` (enqueued via the worker queue): `SELECT * FROM memory_meta WHERE next_review_at <= now() AND decayed = 0 ORDER BY next_review_at LIMIT 150` — this is the replay queue.
4. For each due memory, **one LLM call**: *"This memory is due for consolidation. Restate it durably: merge with any newer overlapping memory if one exists, correct staleness, keep the essential content. Return JSON {text, still_valid, merged_with[]}."*
   - `still_valid=false` → archive to `notes` with an invalidation note (humans correct misremembered facts; Sage should too).
   - merged → `retain` the new durable version with `supersedes=[old ids]`, archive the originals, **re-embed once**.
   - success → `review_count+=1`, `strength=min(1, strength+0.15)`, `stability_hours*=1.6`, reschedule `next_review_at`.
5. Re-embed only when content changed. If unchanged, skip vector work — consolidation is durable restatement, not re-indexing.

---

## 2. Forgetting curves — decay in retrievability, not deletion

**Mechanism.** Retention decays exponentially after encoding unless re-exposure or retrieval happens; each successful retrieval re-boosts the trace and slows its future decay (the testing effect).

**Citation.** Ebbinghaus (1885) — the forgetting curve; Roediger & Karpicke, *Psych. Sci.* 17:249–255 (2006) — retrieval practice strengthens memory more than re-study.

**What decaying memories should do.**
1. Compute retention on every recall and every night:
   `retention = strength × exp(-delta_hours / stability_hours)`, with `stability_hours = 24 × 2^min(review_count, 8) × (1 + salience)` — emotional and frequently-rehearsed material decays slower, exactly as in humans.
2. **Recall re-ranking (the forgetting curve in action):** `final_score = similarity × (0.3 + 0.7 × retention)`. Old, unreinforced memories sink below the recall `--threshold` — they become *harder* to retrieve, not gone. Retrieval failure ≠ erasure.
3. **Decay thresholds:**
   - `retention < 0.35` → move to `notes` shelf (Hindsight's low-priority space). Excluded from default recall; still findable with a strong query.
   - `retention < 0.12` AND last review > 90 days → mark `decayed=1`, cold-archive.
   - Hard delete **only** when: `decayed=1` AND age > 180 days AND `recall_count=0` AND `salience < 0.3` AND `signal != high`. Write a tombstone row first.
4. **Retrieval strengthens (testing effect):** every successful recall → `recall_count+=1`, `strength=min(1, strength+0.15)`, `stability_hours*=1.5`, `last_recalled_at=now()`. Frequently-asked-about topics become more durable — the human effect.
5. Decay can downgrade a high-signal memory to `notes`, but never delete it.

---

## 3. Emotional salience — the amygdala's stamp

**Mechanism.** Emotionally arousing events are tagged at encoding; the amygdala then boosts hippocampal consolidation, so those memories are stored more strongly and survive far longer.

**Citation.** McGaugh, *Science* 287:248–251 (2000) — arousal and amygdala modulation of consolidation; Cahill & McGaugh, *Nature* 377:295–296 (1995) — amygdala activity at encoding predicts later emotional memory.

**How to tag emotional salience.**
1. Extend the retain extraction prompt to return `{fact, memory_type, emotion, arousal(0..1), valence(-1..+1), stakes}`. Map `arousal >= 0.7` → `signal=high`, `0.4–0.7` → `medium`, else `low` — this is the explicit bridge to your existing `signal=high` records.
2. Merge **behavioral signals** (humans tag importance through attention, not introspection):
   - explicit user markers ("important / remember / don't forget / critical", CAPS, urgency) → +0.2 arousal;
   - topic is inside the active project (focus match) → +0.1;
   - memory keeps getting recalled → salience creeps up (+0.05/recall, cap +0.25) — interest is salience.
3. **Salience acts like the amygdala:** initial `strength += 0.4 × arousal`; `stability ×= (1 + salience)` (decays slower); recall score multiplier `× (1 + 0.8 × salience)`; consolidation intervals ×0.7 (reviewed more often).
4. Guardrails: cap the high-signal fraction of the store at ~15% so salience doesn't drown everything; route negative high-arousal memories (frustration/errors) into `reflect` so they become *lessons*, not grudges.

---

## 4. Episodic vs semantic recall — two stores, two retrieval routes

**Mechanism.** Episodic memory stores personally-experienced events bound to time/place; semantic memory stores generalized facts removed from any single event. Recall should answer "what happened when" vs "what is true" with different machinery.

**Citation.** Tulving (1972), *Organization of Memory* — the episodic/semantic distinction; McClelland, McNaughton & O'Reilly, *Psych. Rev.* 102:419–457 (1995) — gist is extracted from many overlapping episodes.

**How recall separates facts from events.**
1. Tag on retain: the extraction prompt classifies `memory_type`: **episodic** (discrete event: "we deployed X on Tuesday" — has `occurred_at`/participants/project) vs **semantic** (standing fact/preference/rule: "user prefers Tailwind" — dateless). Store episodes in shelf `episodes`, facts in shelf `facts`; keep `default` for conversational context.
2. Episodic records carry `occurred_at`; semantic records carry `last_confirmed` (bumped on every consistent re-encounter — semantic knowledge strengthens by repetition, like humans).
3. **Intent-routed recall:**
   - "how do I / what is / generally / does user prefer" → **semantic path**: search `facts` shelf, threshold 0.55, return assertions;
   - "when did / did we / remember the time / what happened" → **episodic path**: search `episodes` shelf, order by `occurred_at`, return event sequences;
   - ambiguous → run both, return two labeled blocks ("Facts" / "Events") — never silently mix them.
4. **Reflect is the semanticizer** (this *is* hippocampal→cortical gist extraction): reflections write semantic memories with `source=reflection` and cite their source episodes via `episode_cluster`.
5. Nightly job clusters episodic memories by project/topic (embedding similarity + LLM topic tag); when **≥2 episodes share a topic**, generate one semantic generalization ("across three incidents, user's rule is X") — semantic memory created *from* episodic raw material.

---

## 5. Sleep-like offline reprocessing — the nightly job

**Mechanism.** Sleep replays recent traces to neocortex and *prioritizes* goal-relevant memories; unimportant material is triaged out at the same time (memory triage).

**Citation.** Wilson & McNaughton (1994); Stickgold & Walker, *Nat. Neurosci.* 16:139–145 (2013) — sleep-dependent memory triage: goal-relevant memories are preferentially processed.

**How the nightly consolidation job works** — `sage_sleep` worker, cron 03:00 VPS time, enqueued on the worker queue. Idempotent, ~90-min timebox, per-memory fault isolation.
1. **Snapshot** counts per shelf → `sleep.log` (cheap observability of the brain each night).
2. **Replay pass:** run the consolidation worker (section 1) on all due memories, **ordered by focus weight of their project — goal-relevant first**, mirroring sleep triage.
3. **Consolidate pass:** run Hindsight `consolidate` per shelf (`default`, `episodes`, `facts`) to merge near-duplicate vectors/records.
4. **Reflect pass:** run `reflect` over *today's* episodic memories (cap ~50) → insights land in `facts` with `source=reflection`.
5. **Semanticize pass:** episodic clusters ≥2 → semantic generalizations (section 4.5).
6. **Triage pass:** recompute retention for everything touched; downgrade decayed → `notes`; mark dead; tombstone-eligible only. Low-attention records are processed here, not in replay.
7. **Reschedule & focus decay:** write `next_review_at` for reviewed memories; decay focus weights ×0.8 (section 6).

Fault tolerance: each memory processed in its own try/except — a failure skips that memory, never kills the night. LLM call budget per night (e.g. 300) so cost is bounded and predictable.

---

## 6. Attention / focus — the gating layer

**Mechanism.** Working memory holds only ~4 chunks; attention selects what gets encoded and what gets retrieved. Goal-relevant information is preferentially processed; everything else is filtered early.

**Citation.** Cowan, *Behav. Brain Sci.* 24:87–114 (2001) — working-memory capacity ~4 chunks; Stickgold & Walker (2013) — goal relevance gates consolidation.

**How Sage gets a focus mechanism.**
1. **Focus stack:** table `focus(project, weight 0..1, last_active_at)`. Tag every retain with `project` (passed by the API or inferred by the LLM). On activity: `weight = min(1, weight × 1.5 + 0.3)`; nightly, all weights ×0.8 (attention decays when you look away).
2. **Encoding gate (what gets remembered):** `attention = 0.5 + 0.4 × focus_match + 0.1 × novelty`.
   - `attention ≥ 0.7` → retain immediately, salience+;
   - `0.35–0.7` → normal retain, slightly longer first interval;
   - `< 0.35` (noise: status polls, ambient chatter) → **defer to the intake queue** instead of retaining — humans don't encode everything they perceive. The nightly job drains the queue at low priority with high decay.
   - **Load cap:** max ~20 retains/hour; surplus queues into intake. Batch extraction to one LLM call per ~5 messages. This is the cognitive-load ceiling.
3. **Retrieval gate (what comes back):** recall re-ranks with `score ×= (1 + 1.5 × focus_weight(memory.project))` — active-project memories dominate, like goal-directed attention; recently recalled ids get ×1.3 within the session (working-memory priming); feed at most **6–9 memory chunks** to the LLM per answer (respect ~4-chunk capacity — more context ≠ better answers).
4. Focus weight feeds the nightly triage: low-focus, low-attention, low-salience memories are the *first* decay candidates. The store naturally converges to what the user actually works on — which is what human memory converges to.

---

## Build sequencing

1. **Week 1:** sidecar `memory_meta` + `memory_type`/`signal` tagging in the retain prompt + intent-routed recall (biggest visible win: facts vs events).
2. **Week 2:** retention scoring + decay-aware recall re-ranking + retrieval-reinforcement — "forgetting" becomes real.
3. **Week 3:** consolidation worker with expanding intervals (re-extraction scheduling).
4. **Week 4:** nightly `sage_sleep` job: replay → consolidate → reflect → semanticize → triage → reschedule.
5. **Week 5:** salience boosts + focus stack + intake caps.

## One-line principles

- Forgetting = reduced accessibility, never silent erasure.
- Rehearsal = re-extraction with growing gaps, not re-indexing.
- Emotion = a multiplier on storage strength, tagged once at encoding.
- Facts and events live in different shelves and answer different questions.
- The night worker does what the day worker must not: merge, reflect, decay, reschedule.
- Attention gates both what enters memory and what leaves it.