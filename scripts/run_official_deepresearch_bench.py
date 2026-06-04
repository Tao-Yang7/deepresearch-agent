#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Bridge local generated data to the official DeepResearch Bench repository.

This script does not reimplement the official evaluator. It prepares the
official repository's expected data directories, validates required API keys,
and optionally syncs this project's generated `query.jsonl` / `raw_data`.

Execution of the official evaluator is only attempted when:
1. the official repository exists locally, and
2. a runnable shell environment is available.

On this Windows setup, the most common outcome is `--sync-only`, because the
official pipeline is shell-first.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def _required_env(mode: str) -> tuple[bool, list[str]]:
    missing: list[str] = []
    if not (os.getenv("OPENAI_API_KEY") or os.getenv("OPENROUTER_API_KEY")):
        missing.append("OPENAI_API_KEY or OPENROUTER_API_KEY")
    if mode in {"fact", "all"} and not os.getenv("JINA_API_KEY"):
        missing.append("JINA_API_KEY")
    return (len(missing) == 0, missing)


def _resolve_file(path_str: str) -> Path:
    path = Path(path_str).expanduser().resolve()
    if not path.exists():
        raise FileNotFoundError(path)
    return path


def _copy_if_exists(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def _write_manifest(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _find_shell() -> str | None:
    for candidate in ("bash", "sh"):
        resolved = shutil.which(candidate)
        if resolved:
            return resolved
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description="Sync local outputs into the official DeepResearch Bench repo")
    parser.add_argument("--official_repo", type=str, default="third_party/deep_research_bench_official")
    parser.add_argument("--benchmark_root", type=str, default="external/official_deepresearch_bench_workspace")
    parser.add_argument("--model_name", type=str, default="deepresearch_agent")
    parser.add_argument("--mode", type=str, choices=["race", "fact", "all"], default="all")
    parser.add_argument("--sync-only", action="store_true")
    args = parser.parse_args()

    load_dotenv(PROJECT_ROOT / ".env")
    load_dotenv(PROJECT_ROOT / ".env.local", override=True)

    benchmark_root = Path(args.benchmark_root).expanduser().resolve()
    official_repo = Path(args.official_repo).expanduser().resolve()

    query_path = _resolve_file(str(benchmark_root / "data" / "prompt_data" / "query.jsonl"))
    raw_data_path = _resolve_file(str(benchmark_root / "data" / "test_data" / "raw_data" / f"{args.model_name}.jsonl"))

    repo_exists = official_repo.exists()
    run_script = official_repo / "run_benchmark.sh"

    manifest = {
        "official_repo": str(official_repo),
        "repo_exists": repo_exists,
        "run_script_exists": run_script.exists(),
        "query_path": str(query_path),
        "raw_data_path": str(raw_data_path),
        "mode": args.mode,
    }

    if repo_exists:
        dst_query = official_repo / "data" / "prompt_data" / "query.jsonl"
        dst_raw = official_repo / "data" / "test_data" / "raw_data" / f"{args.model_name}.jsonl"
        _copy_if_exists(query_path, dst_query)
        _copy_if_exists(raw_data_path, dst_raw)
        manifest["synced_query_path"] = str(dst_query)
        manifest["synced_raw_data_path"] = str(dst_raw)

    env_ready, missing = _required_env(args.mode)
    manifest["env_ready"] = env_ready
    manifest["missing_env"] = missing

    shell_path = _find_shell()
    manifest["shell_path"] = shell_path

    if args.sync_only or not repo_exists or not run_script.exists() or shell_path is None:
        manifest["can_execute_official_pipeline"] = bool(repo_exists and run_script.exists() and shell_path and env_ready)
        manifest["status"] = "synced_only"
        output_path = benchmark_root / "data" / "test_data" / "manifests" / f"{args.model_name}_official_sync.json"
        _write_manifest(output_path, manifest)
        print(json.dumps(manifest, ensure_ascii=False, indent=2))
        return

    if not env_ready:
        raise RuntimeError(f"Missing required environment variables: {', '.join(missing)}")

    command = [shell_path, str(run_script)]
    completed = subprocess.run(command, cwd=str(official_repo), check=False)
    manifest["status"] = "executed"
    manifest["returncode"] = completed.returncode
    output_path = benchmark_root / "data" / "test_data" / "manifests" / f"{args.model_name}_official_sync.json"
    _write_manifest(output_path, manifest)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    if completed.returncode != 0:
        raise SystemExit(completed.returncode)


if __name__ == "__main__":
    main()
