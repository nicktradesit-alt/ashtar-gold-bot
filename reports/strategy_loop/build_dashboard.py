"""Embed registry.json into the dashboard page -> dashboard.html (open or publish it)."""
import json, pathlib
here = pathlib.Path(__file__).parent
reg = json.loads((here / "registry.json").read_text())["strategies"]
tpl = (here / "dashboard_template.html").read_text()
out = tpl.replace("/*REGISTRY*/[]/*END*/", json.dumps(reg).replace("</", "<\\/"))
(here / "dashboard.html").write_text(out)
print(f"dashboard.html built with {len(reg)} strategies")
