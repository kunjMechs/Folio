"""Create a standalone report exclusively from the packaged synthetic inputs."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import api, store, worker

with store.temporary_workspace():
    name = "Fixture plate"
    api.demo(name)
    while worker.step():
        pass
    project = api.project_data(name)
    assert len(project["sheets"]) == 4 and all(
        s["state"] == "done" for s in project["sheets"]
    )
    first, last = project["sheets"][0], project["sheets"][-1]
    response = api.export(name, "html", first["id"], last["id"])
    assert b"4 visual changes" in response.body and b"6 record changes" in response.body
    Path("docs/example.html").write_bytes(response.body)
