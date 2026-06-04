#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Prepare official DeepResearch Bench inputs for this project.

This script does two things:
1. Export official-style `query.jsonl` from the HF dataset or a local dataset file.
2. Optionally run this agent on those prompts and emit official-style
   `raw_data/<model_name>.jsonl` records:

   {"id": "...", "prompt": "...", "article": "..."}

The output directory layout intentionally mirrors the official repository's
expected structure so the data can be copied or synced directly later:

<benchmark_root>/
  data/
    prompt_data/query.jsonl
    test_data/raw_data/<model_name>.jsonl
    test_data/report_backups/<model_name>/<id>.md
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from evaluation.benchmarks.deepresearch_bench import DeepResearchBench
from src.core.runner import initialize_modules, load_config, run_research, setup_logging


def _load_samples_from_artifact_root(artifact_root: Path, n: int) -> list[dict[str, Any]]:
    samples: list[dict[str, Any]] = []
    for question_file in sorted(artifact_root.rglob("question.json")):
        report_file = question_file.with_name("final_report.md")
        if not report_file.exists():
            continue
        payload = json.loads(question_file.read_text(encoding="utf-8"))
        samples.append(
            {
                "id": str(payload.get("question_id") or payload.get("id") or len(samples)),
                "query": str(payload.get("query") or payload.get("prompt") or "").strip(),
                "reference": "",
                "report": report_file.read_text(encoding="utf-8"),
            }
        )
        if len(samples) >= n:
            break
    return samples


def _detect_language(text: str) -> str:
    cjk = sum(1 for ch in text if "\u4e00" <= ch <= "\u9fff")
    return "zh" if cjk >= max(1, len(text) // 20) else "en"


def _json_dumps(row: dict[str, Any]) -> str:
    return json.dumps(row, ensure_ascii=False)


def _official_dirs(benchmark_root: Path) -> dict[str, Path]:
    prompt_dir = benchmark_root / "data" / "prompt_data"
    raw_dir = benchmark_root / "data" / "test_data" / "raw_data"
    backup_dir = benchmark_root / "data" / "test_data" / "report_backups"
    meta_dir = benchmark_root / "data" / "test_data" / "manifests"
    for path in (prompt_dir, raw_dir, backup_dir, meta_dir):
        path.mkdir(parents=True, exist_ok=True)
    return {
        "prompt_dir": prompt_dir,
        "raw_dir": raw_dir,
        "backup_dir": backup_dir,
        "meta_dir": meta_dir,
    }


def export_queries(samples: list[dict[str, Any]], query_path: Path, overwrite: bool) -> None:
    if query_path.exists() and not overwrite:
        raise FileExistsError(
            f"{query_path} already exists. Pass --overwrite-queries to replace it."
        )

    with query_path.open("w", encoding="utf-8") as fh:
        for sample in samples:
            row = {
                "id": str(sample["id"]),
                "prompt": sample["query"],
                "language": _detect_language(sample["query"]),
            }
            fh.write(_json_dumps(row) + "\n")


def _load_existing_ids(raw_data_path: Path) -> set[str]:
    if not raw_data_path.exists():
        return set()
    ids: set[str] = set()
    with raw_data_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            try:
                ids.add(str(json.loads(line).get("id", "")))
            except json.JSONDecodeError:
                continue
    return ids


def generate_articles(
    samples: list[dict[str, Any]],
    raw_data_path: Path,
    backup_model_dir: Path,
    manifest_path: Path,
    config_path: str | None,
    session_id: str,
    resume: bool,
    log_level: str,
) -> dict[str, Any]:
    logger = logging.getLogger("prepare_official_drb")
    config: dict[str, Any] | None = None
    modules: dict[str, Any] | None = None

    backup_model_dir.mkdir(parents=True, exist_ok=True)
    existing_ids = _load_existing_ids(raw_data_path) if resume else set()
    mode = "a" if resume and raw_data_path.exists() else "w"

    stats = {
        "generated": 0,
        "skipped": 0,
        "failed": 0,
        "failures": [],
    }

    with raw_data_path.open(mode, encoding="utf-8") as raw_fh:
        for idx, sample in enumerate(samples, 1):
            qid = str(sample["id"])
            query = sample["query"]

            if qid in existing_ids:
                logger.info("[%s/%s] skip existing sample %s", idx, len(samples), qid)
                stats["skipped"] += 1
                continue

            logger.info("[%s/%s] generate report for sample %s", idx, len(samples), qid)
            try:
                report = sample.get("report")
                if not report:
                    if config is None or modules is None:
                        config = load_config(config_path)
                        modules = initialize_modules(config, session_id=session_id)
                    report = asyncio.run(run_research(query, config, modules))
                raw_fh.write(
                    _json_dumps(
                        {
                            "id": qid,
                            "prompt": query,
                            "article": report,
                        }
                    )
                    + "\n"
                )
                raw_fh.flush()
                (backup_model_dir / f"{qid}.md").write_text(report, encoding="utf-8")
                stats["generated"] += 1
            except Exception as exc:  # pragma: no cover - operational path
                logger.exception("sample %s failed", qid)
                stats["failed"] += 1
                stats["failures"].append({"id": qid, "error": str(exc)})

    manifest = {
        "timestamp": datetime.now().isoformat(),
        "config_path": config_path or "configs/default.yaml",
        "session_id": session_id,
        "log_level": log_level,
        "num_requested": len(samples),
        **stats,
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare official DeepResearch Bench pipeline inputs")
    parser.add_argument("--benchmark_root", type=str, default="external/official_deepresearch_bench_workspace")
    parser.add_argument("--num_questions", type=int, default=5)
    parser.add_argument("--hf_dataset_id", type=str, default="muset-ai/DeepResearch-Bench-Dataset")
    parser.add_argument("--hf_split", type=str, default="train")
    parser.add_argument("--dataset_path", type=str, default=None)
    parser.add_argument("--artifact_root", type=str, default=None)
    parser.add_argument("--language", type=str, choices=["zh", "en", "all"], default="all")
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--config", type=str, default=None)
    parser.add_argument("--model_name", type=str, default="deepresearch_agent")
    parser.add_argument("--session_id", type=str, default="official_deepresearch_bench")
    parser.add_argument("--queries_only", action="store_true")
    parser.add_argument("--overwrite-queries", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--log_level", type=str, default="INFO", choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    args = parser.parse_args()

    load_dotenv(PROJECT_ROOT / ".env")
    load_dotenv(PROJECT_ROOT / ".env.local", override=True)
    setup_logging(args.log_level)
    logger = logging.getLogger("prepare_official_drb")

    benchmark_root = Path(args.benchmark_root).expanduser().resolve()
    dirs = _official_dirs(benchmark_root)

    if args.artifact_root:
        samples = _load_samples_from_artifact_root(
            Path(args.artifact_root).expanduser().resolve(),
            args.num_questions,
        )
        if args.language in {"zh", "en"}:
            samples = [s for s in samples if _detect_language(s.get("query", "")) == args.language]
        if args.offset:
            samples = samples[args.offset:]
        samples = samples[: args.num_questions]
    else:
        bench = DeepResearchBench(
            hf_dataset_id=args.hf_dataset_id,
            split=args.hf_split,
            local_path=args.dataset_path,
        )
        language = None if args.language == "all" else args.language
        samples = bench.get_samples(args.num_questions, language=language, offset=args.offset)
    if not samples:
        raise RuntimeError("No DeepResearch Bench samples were loaded.")

    query_path = dirs["prompt_dir"] / "query.jsonl"
    export_queries(samples, query_path, overwrite=args.overwrite_queries or not query_path.exists())
    logger.info("official query file prepared: %s", query_path)

    if args.queries_only:
        print(json.dumps(
            {
                "benchmark_root": str(benchmark_root),
                "query_path": str(query_path),
                "num_queries": len(samples),
                "language": args.language,
                "raw_data_prepared": False,
            },
            ensure_ascii=False,
            indent=2,
        ))
        return

    raw_data_path = dirs["raw_dir"] / f"{args.model_name}.jsonl"
    backup_model_dir = dirs["backup_dir"] / args.model_name
    manifest_path = dirs["meta_dir"] / f"{args.model_name}.json"
    manifest = generate_articles(
        samples=samples,
        raw_data_path=raw_data_path,
        backup_model_dir=backup_model_dir,
        manifest_path=manifest_path,
        config_path=args.config,
        session_id=args.session_id,
        resume=args.resume,
        log_level=args.log_level,
    )
    print(json.dumps(
        {
            "benchmark_root": str(benchmark_root),
            "query_path": str(query_path),
            "raw_data_path": str(raw_data_path),
            "language": args.language,
            "backup_dir": str(backup_model_dir),
            "manifest_path": str(manifest_path),
            "manifest": manifest,
        },
        ensure_ascii=False,
        indent=2,
    ))


if __name__ == "__main__":
    main()
