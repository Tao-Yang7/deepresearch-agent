# Official DeepResearch Bench Pipeline

本仓库提供与官方 `DeepResearch Bench` 对接的数据准备与同步脚本，用于生成官方评测所需的输入文件，并在本地或远程官方仓库中执行后续评测流程。

## 目标输出格式

官方评测所需的模型输出格式为：

```json
{"id":"...", "prompt":"...", "article":"..."}
```

对应需要准备的两个文件：

1. `query.jsonl`
2. `raw_data/<model_name>.jsonl`

## 目录结构

脚本会默认在以下目录下生成官方格式数据：

```text
external/official_deepresearch_bench_workspace/
  data/
    prompt_data/query.jsonl
    test_data/raw_data/<model>.jsonl
    test_data/report_backups/<model>/<id>.md
    test_data/manifests/<model>.json
```

## 脚本

### 1. 仅生成官方格式 query

```powershell
$env:PYTHONPATH='.'
python scripts/prepare_official_deepresearch_bench.py `
  --queries_only `
  --num_questions 5 `
  --overwrite-queries
```

### 2. 生成官方格式模型输出

```powershell
$env:PYTHONPATH='.'
python scripts/prepare_official_deepresearch_bench.py `
  --num_questions 5 `
  --model_name openai_bocha_4o `
  --config configs/openai_bocha.yaml `
  --resume
```

输出包括：

- `query.jsonl`
- `raw_data/<model>.jsonl`
- 每题对应的 Markdown 报告备份
- 生成 manifest

### 3. 同步到官方仓库

```powershell
$env:PYTHONPATH='.'
python scripts/run_official_deepresearch_bench.py `
  --official_repo path\to\deep_research_bench `
  --benchmark_root external/official_deepresearch_bench_workspace `
  --model_name openai_bocha_4o `
  --sync-only
```

该脚本会校验：

- 官方仓库路径
- `query.jsonl`
- `raw_data/<model>.jsonl`
- 所需 API Key

## 执行官方评测所需环境

若要真正执行官方评测器，仍需具备：

1. 官方 `deep_research_bench` 仓库副本
2. 可执行其 shell 脚本的环境
3. `OPENAI_API_KEY` 或 `OPENROUTER_API_KEY`
4. 对于 `FACT`，还需要相应网页读取/抓取所需的配置

## 说明

本仓库提供的是官方评测所需数据的准备与同步能力，不直接内置官方 benchmark 源码本体。实际评测执行应在官方仓库环境中完成。
