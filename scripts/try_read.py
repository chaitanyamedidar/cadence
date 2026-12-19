"""Read a prescription file, then draft a plan from what was read. Costs about 3 cents.

    uv run python scripts/try_read.py evals/samples/prescription.png
"""
import base64
import mimetypes
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import plan_builder  # noqa: E402

path = Path(sys.argv[1])
read = plan_builder.read_document(base64.b64encode(path.read_bytes()).decode(), mimetypes.guess_type(path.name)[0])
print("--- read from", path.name, "\n" + read["text"], "\nunreadable:", read["unreadable"])
out = plan_builder.draft_plan(read["text"], "Asha", "en-IN")
print("--- plan")
for i in out["plan"]["items"]:
    f = i["flag"]
    rule = "no alert" if not f else f["kind"] + (f" {f['limits']}" if f["limits"] else "") + (f" days={f['days']}" if f["kind"] == "if_no_days" else "")
    print(f"{i['label']:34} {i['kind']:12} {rule:24} Q: {i['question']}")
print("questions:", *[q["ask"] for q in out["questions"]], sep="\n  ")
print("unclear:", *out["unclear"], sep="\n  ")
