"""Entry point. Currently runs Stage 1 only: ingest + structural validation -> issues.json."""
import json
from pathlib import Path

from .validate import run_checks

OUTPUT = Path(__file__).resolve().parent.parent / "output"


def main():
    OUTPUT.mkdir(exist_ok=True)
    issues = run_checks()
    (OUTPUT / "issues.json").write_text(json.dumps(issues, indent=2))
    print(f"Wrote {len(issues)} issues to {OUTPUT / 'issues.json'}")


if __name__ == "__main__":
    main()
