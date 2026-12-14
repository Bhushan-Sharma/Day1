import argparse
import asyncio
import sys

from app.llm.gateway import get_llm_gateway

from .runner import run


def main() -> int:
    parser = argparse.ArgumentParser(description="Run model evals against the configured LLM.")
    parser.add_argument("--suite", choices=["triage", "extraction"], action="append")
    parser.add_argument("--min", type=float, default=0.85, help="Minimum accuracy (0-1).")
    args = parser.parse_args()
    gateway = get_llm_gateway()
    if not gateway.configured:
        print("No LLM provider configured: set an API key in backend/.env.")
        return 2
    results = asyncio.run(run(gateway, args.suite or ["triage", "extraction"]))
    for r in results:
        mark = "PASS" if r.passed else "FAIL"
        detail = "" if r.passed else "  - " + "; ".join(r.problems)
        print(f"{mark}  {r.suite:<10} {r.id:<22} {r.latency_ms:>6} ms{detail}")
    passed = sum(r.passed for r in results)
    accuracy = passed / len(results) if results else 0.0
    print(f"\n{passed}/{len(results)} passed, accuracy {accuracy:.0%} (minimum {args.min:.0%})")
    return 0 if accuracy >= args.min else 1


if __name__ == "__main__":
    sys.exit(main())
