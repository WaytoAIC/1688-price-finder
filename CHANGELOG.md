# Changelog

## [0.2.2] - 2026-12-23

### Changed

- Example commands in `README.md`, `scripts/price1688.py` and `scripts/feedback.py` now use a placeholder offer ID (`000000000001`) instead of a real listing. Replace it with the offer you want to check. No behaviour change

### 中文

- `README.md`、`scripts/price1688.py`、`scripts/feedback.py` 的示例命令改用占位编号 `000000000001`，不再写一家真实货源；用的时候换成你要看的商品编号。功能没有变化

## [0.2.1] - 2026-12-22

### Fixed

- Step 5 (purchase cost) no longer mistakes a unit price for the price of a whole pack. When unit price × pack count passed 80% of the selling price, the old rule assumed the listing price already covered the full pack and recorded a single unit price, so the dearer the item, the cheaper it looked. Multi-packs are now always unit price × pack count. The cost-tier band check is unchanged and decides the rest: inside the band the total is used, outside it the band's upper limit is used and marked as an estimate (`推算`). Example in the multi-pack tier: 12 pieces at ¥15 each, sold for $20 (¥140). A pack costs ¥180; the old version recorded ¥15, this one records the upper limit, ¥39.2, as an estimate
- When that total passes 80% of the selling price, the notes now say it may be a set price and to ask the supplier how many pieces are in a set. Goods really priced by the set come out too expensive, mostly as estimates; that costs one question, while the old error could pass a losing product
- Recalculate two kinds of results saved by v0.1.0–v0.2.0: those with the source `1688按整套价`, and multi-packs in the heavy-goods tier (`大件重货`) marked `推算`, a few of which now keep the real total. With the default bands every other cost stays the same

### Added

- `tests/test_purchase_cost.py` for step 5, including a grid comparison against the v0.2.0 rule. Runs offline: `python3 -m unittest discover -s tests`

### 中文

- 修复第⑤步定采购成本：不再把单件价当成整套价。旧规则在"单件价 × 件数"超过售价 80% 时，就认为货盘价已经是整套的价、只记一个单价，结果越贵的品越像便宜货。现在多件装一律按"单件价 × 件数"算；成本档区间校验没动，算出来在区间内就用，出了区间改用区间上限、标"推算"。例（多件套批量包）：12 件装、单件 ¥15、售价 $20（¥140），一套要 ¥180；旧版记成 ¥15，现在记区间上限 ¥39.2、标"推算"
- 乘出来超过售价 80% 时，说明里提醒「可能是整套价，询盘先核一套几件」。真按整套标价的货会算贵，多半落到"推算"：代价是多问一句，旧规则的代价是把亏钱的品当成能做
- v0.1.0–v0.2.0 存下的结果有两种要重算：来源写着「1688按整套价」的；成本档是大件重货、来源写着「推算」的多件装（其中少数现在会按乘出来的实价记）。成本档用默认区间的，其他成本不变
- 新增 `tests/test_purchase_cost.py`，只测第⑤步，含和 v0.2.0 规则的网格对照，不联网：`python3 -m unittest discover -s tests`

## [0.2.0] - 2026-12-11

### Added

- Codex engine: title facts, search keywords and the listing check can run on `codex exec`, so Codex users no longer need Claude Code. Picked automatically inside Codex or when installed in Codex's skills folder; `PRICE1688_ENGINE=codex|claude` overrides. Claude Code users see no change
- The Codex child process runs read-only in an empty directory with shell, web search, plugins and your own config turned off, because listing titles are untrusted text. `PRICE1688_CODEX_USER_CONFIG=1` loads your config for custom model providers
- `agents/openai.yaml` for the Codex skill list; per-engine eval baseline `evals/baseline-codex.json` (`gpt-6.2-sol`, medium: false-pass 0/11, false-reject 1/9)

### Changed

- Copies already installed under `~/.codex/skills` switch from `claude -p` to `codex exec` on upgrade. Set `PRICE1688_ENGINE=claude` to keep the old behaviour

### 中文

- 新增 Codex 引擎：读标题、写搜索词、逐条核对可以走 `codex exec`，Codex 用户不再需要装 Claude Code。在 Codex 里运行或装在 Codex 的 skills 目录时自动选用，`PRICE1688_ENGINE=codex|claude` 可指定；Claude Code 用户没有变化
- 货盘标题是外部文本，所以 Codex 子进程只读、在空目录里跑，关掉命令行、联网搜索、插件，也不读你的个人配置；用自定义模型服务商的设 `PRICE1688_CODEX_USER_CONFIG=1`
- 新增 `agents/openai.yaml`（Codex 技能列表里的显示信息）和 Codex 单独的评测基线 `evals/baseline-codex.json`（`gpt-6.2-sol`、medium：错放 0/11，错杀 1/9）
- 注意：以前装在 `~/.codex/skills` 的，升级后会从 `claude -p` 换成 `codex exec`；想保持原样就设 `PRICE1688_ENGINE=claude`

## [0.1.1] - 2026-11-25

### Changed

- Checker prompt (`scripts/prompts/judge.md`) v2 → v3, pack-count item only: it now checks whether the listing is the same combination and no longer compares quantities. An N-pack need against a single-piece listing (or another count, or no count stated) is consistent, and the minimum order quantity is not a pack count. It is a conflict only when the combination differs: the need is a kit of different items and the listing is just one of them, or the need is a single item and the listing bundles something else. A consistent pack count says nothing about style, spec or model fit, which are still judged on their own. The style / spec / model items, confidence, output format, `verdict_of` and the default model are unchanged
- Why: v2 said "single-piece listing = consistent", but its only counter-example ("a 27-piece bracelet set vs a single extension chain = conflict", which is also eval case p19) read as "N-pack vs single piece = conflict", so the model kept rejecting multi-pack needs against single-piece listings and sometimes took the MOQ for the pack count. v3's counter-example is a cocktail kit that is not in the eval set
- Frozen set, `claude-sonnet-4-6`, two v3 runs against a same-day v2 run: false-pass 0/11 → 0/11 and 0/11; false-reject 3/9 → 1/9 and 0/9 (both pack-count rejections gone; the case that flips is a style call). `evals/baseline.json` re-recorded on v3. Internal 115 labelled rows, same comparison: false-pass 1/87 → 1/87, false-reject 19/28 → 12/28

### 中文

- 核对提示词（`scripts/prompts/judge.md`）v2 → v3，只改第 4 项「件数」：只判是不是同一种组合、不比数量。需求 N 件装、货盘单件（或别的件数、没写几件）=一致，起订量和件数无关；组合不同才矛盾：需求是几样不同东西配成的套装、货盘只是其中一样，或需求是单样东西、货盘却搭了别的东西一起卖。件数一致只说明组合对得上，款/规格/型号照前三项单独判。款/规格/型号三项、把握、输出格式、`verdict_of`、默认模型都没动
- 起因：v2 写了「单件货盘=一致」，唯一的反例「要 27 件手链套装、来的是单条延长链=矛盾」（也就是评测用例 p19）读起来却像「N 件装 vs 单件=矛盾」，模型常把多件装需求配单件货盘判矛盾，有时还把起订量当件数。v3 的反例换成评测集里没有的调酒套装
- 评测（冻结集，`claude-sonnet-4-6`，v3 两遍对比同日 v2）：错放 0/11 → 0/11、0/11；错杀 3/9 → 1/9、0/9（两条件数误杀都救回，来回翻的那条是款的判断）。`evals/baseline.json` 已按 v3 重记。内部 115 条真实标注同样对比：错放 1/87 → 1/87，错杀 19/28 → 12/28

## [0.1.0] - 2026-11-19

### Added

- `scripts/price1688.py` with five entry points: `find` / `image` / `keyword` / `category` / `offer`
- Five-step flow: read title facts (twice) → cost tier → image + text search → per-listing check with a three-state verdict decided in code → purchase cost from the first-order tier price, pack conversion and a cost-tier band check
- `scripts/feedback.py` negative-feedback ledger (`add` / `report` / `to-eval`)
- `evals/run_eval.py` with a 20-case frozen set and an optional rolling set; baseline false-pass 0/11, false-reject 2/9
- `install.sh` for Claude Code (default), Codex, OpenClaw or a custom directory

### 中文

- 首个公开版本：五种入口、五步查价（读标题记事实 → 定成本档 → 双路找货 → 逐条核货 → 定采购成本）、负反馈台账、核对器评测、一键安装
