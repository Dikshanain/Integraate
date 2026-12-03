"""Minimal local UI: upload the data files, watch the pipeline run stage by stage, download
outputs. Single-user demo server - not meant to handle concurrent runs.
"""
import json
import os
import queue
import sys
import threading
import uuid
from pathlib import Path

from flask import Flask, Response, request, send_from_directory

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src import write_output  # noqa: E402

REQUIRED_FILES = [
    "entities.csv", "tb_us.csv", "tb_uk.csv", "tb_in.csv", "map_uk.csv", "map_in.csv",
    "group_coa.csv", "in_pl_monthly.csv", "prior_year_group.csv", "intercompany.csv",
    "subledger_controls.csv", "fx_rates.csv", "adjustments.json",
]

UPLOADS = Path(__file__).resolve().parent / "uploads"
app = Flask(__name__, static_folder=None)


@app.route("/")
def index():
    return send_from_directory(Path(__file__).resolve().parent, "index.html")


@app.route("/upload", methods=["POST"])
def upload():
    """Runs strictly on what was uploaded - no fallback to sample data, no silently dropping
    unrecognized files. The upload must be exactly the 13 required filenames, or it's rejected
    with the specifics (missing/extra), so the pipeline never runs on data you didn't provide.
    """
    files = request.files.getlist("files")
    uploaded_names = {f.filename for f in files}
    missing = sorted(set(REQUIRED_FILES) - uploaded_names)
    extra = sorted(uploaded_names - set(REQUIRED_FILES))
    if missing or extra:
        return {"error": "upload must be exactly the 13 required files", "missing": missing, "extra": extra}, 400

    run_dir = UPLOADS / uuid.uuid4().hex
    run_dir.mkdir(parents=True)
    for f in files:
        f.save(run_dir / f.filename)
    return {"run_id": run_dir.name}


@app.route("/run/<run_id>")
def run(run_id):
    run_dir = UPLOADS / run_id
    if not run_dir.is_dir():
        return "unknown run_id", 404

    def stream():
        events = queue.Queue()

        def worker():
            os.environ["NORTHWIND_DATA_DIR"] = str(run_dir)
            try:
                write_output.run(on_progress=lambda label: events.put({"step": label}))
                events.put({"done": True})
            except Exception as e:
                events.put({"error": str(e)})

        threading.Thread(target=worker, daemon=True).start()
        while True:
            event = events.get()
            yield f"data: {json.dumps(event)}\n\n"
            if "done" in event or "error" in event:
                break

    return Response(stream(), mimetype="text/event-stream")


@app.route("/output/<name>")
def output_file(name):
    return send_from_directory(write_output.OUTPUT, name)


if __name__ == "__main__":
    app.run(port=5000, threaded=True)
