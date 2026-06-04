# Official DeepResearch Bench Pipeline

This project now includes a bridge layer for the official `DeepResearch Bench`
evaluation flow.

## Current status

- The local repository did **not** previously contain official-format benchmark inputs.
- Official-format data is now generated under:
  - `external/official_deepresearch_bench_workspace/data/prompt_data/query.jsonl`
  - `external/official_deepresearch_bench_workspace/data/test_data/raw_data/<model>.jsonl`
- The official evaluator itself is **not vendored** in this repository.

## What "data prepared" means

For the official benchmark, your model outputs must be stored as:

```json
{"id":"...", "prompt":"...", "article":"..."}
```

The two required inputs are:

1. `query.jsonl`
2. `raw_data/<model_name>.jsonl`

Before these scripts were added, that data was **not prepared**.

## Scripts

### 1. Prepare official-format queries only

```powershell
$env:PYTHONPATH='.'
python scripts/prepare_official_deepresearch_bench.py `
  --queries_only `
  --num_questions 5 `
  --overwrite-queries
```

### 2. Prepare official-format model outputs

```powershell
$env:PYTHONPATH='.'
python scripts/prepare_official_deepresearch_bench.py `
  --num_questions 5 `
  --model_name openai_bocha_4o `
  --config configs/openai_bocha.yaml `
  --resume
```

This produces:

- `external/official_deepresearch_bench_workspace/data/prompt_data/query.jsonl`
- `external/official_deepresearch_bench_workspace/data/test_data/raw_data/openai_bocha_4o.jsonl`
- markdown backups for each generated report
- a generation manifest JSON

### 3. Sync data into the official repository

```powershell
$env:PYTHONPATH='.'
python scripts/run_official_deepresearch_bench.py `
  --official_repo path\to\deep_research_bench `
  --benchmark_root external/official_deepresearch_bench_workspace `
  --model_name openai_bocha_4o `
  --sync-only
```

This validates:

- official repo path
- `query.jsonl`
- `raw_data/<model>.jsonl`
- required API keys for the requested mode

## Official evaluator requirements

To execute the official evaluator, you still need:

1. A local clone of the official repository
2. A shell environment that can run its shell-first pipeline
3. `OPENAI_API_KEY` or `OPENROUTER_API_KEY`
4. `JINA_API_KEY` for `FACT`

## Important limitation

This repository now prepares and syncs the official-format data, but it does not
ship the official benchmark source code itself. On the current Windows machine,
the blocking issues are usually:

- no local official repo clone
- no `bash` / shell runtime for `run_benchmark.sh`

Once those are available, the generated data can be copied directly into the
official repo and evaluated there.
