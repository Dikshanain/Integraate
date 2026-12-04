"""Entry point: run the full consolidation pipeline and write every required file to /output."""
import sys

from .write_output import run

if __name__ == "__main__":
    try:
        run()
    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)
