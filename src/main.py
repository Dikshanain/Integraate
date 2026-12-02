"""Entry point: run the full consolidation pipeline and write every required file to /output."""
from .write_output import run

if __name__ == "__main__":
    run()
