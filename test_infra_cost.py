import re
import sys
import cost_tracker
q = chr(34)
res = []
def check(name, ok):
    res.append(ok)
    print(("PASS " if ok else "FAIL ") + name)
ui = open("ui.html").read()
api = open("api_server.py").read()
check("I1 the page has no hard-coded infra numbers", not re.search(r"34\.79\s*/\s*20", ui))
check("I2 the page reads the infra cost from the server", "/cost/infra" in ui and "infraCostPerJob" in ui)
check("I3 the endpoint exists and uses the shared rolling count", "/cost/infra" in api and "_get_rolling_monthly_job_count()" in api.split("/cost/infra")[1][:600])
check("I4 backend maths (block 162): 4 other videos + this one -> monthly cost / 5", abs(cost_tracker.get_infra_cost_per_job(4) - cost_tracker.VPS_MONTHLY_EUR / 5) < 1e-9)
check("I5 no count passed -> the documented fallback; 0 other videos -> the whole rent on this one", abs(cost_tracker.get_infra_cost_per_job(None) - cost_tracker.VPS_MONTHLY_EUR / cost_tracker.MONTHLY_JOBS_DEFAULT) < 1e-9
      and abs(cost_tracker.get_infra_cost_per_job(0) - cost_tracker.VPS_MONTHLY_EUR) < 1e-9)
# 2026-12-03 (block 159): the ACTUAL cost uses the same rolling count as the estimate (was a fixed 34.79/20 = 1.74 EUR)
sc = [{"duration": 5}] * 6
a35 = cost_tracker.calculate_actual_cost(sc, ["luma"] * 6, [], model_tier="luma", actual_monthly_jobs=35)
e35 = cost_tracker.estimate_job_cost(sc, model_tier="luma", actual_monthly_jobs=35)
check("I6 actual infra = estimate infra = monthly cost / 36 (35 others + itself)", abs(a35["infra_eur"] - round(cost_tracker.VPS_MONTHLY_EUR / 36, 4)) < 1e-9 and abs(a35["infra_eur"] - e35["infra_eur"]) < 1e-9)
check("I7 no fixed constant left; _record_actual_cost passes the rolling count", not hasattr(cost_tracker, "INFRA_COST_PER_JOB")
      and "actual_monthly_jobs=_get_rolling_monthly_job_count(exclude_job=job_id)" in api.split("def _record_actual_cost")[1][:1800])
check("I8 the formatted cost carries its server share (used by the daily cap)", cost_tracker.format_cost_display(a35)["infra_eur"] == round(cost_tracker.VPS_MONTHLY_EUR / 36, 4))
import importlib, types
src = open("api_server.py").read().split("def _redo_scene_eur")[1][:700]
check("I9 redo price = calculate_rework_cost (the function of a real rework)", "one_scene_rework_eur(" in src
      and abs(cost_tracker.one_scene_rework_eur("luma", "720p") - cost_tracker.calculate_rework_cost([{"duration": 5}], ["luma"], model_tier="luma", resolution="720p")["total_eur"]) < 1e-12)
r720 = cost_tracker.calculate_rework_cost([{"duration": 5}], ["luma"], model_tier="luma", resolution="720p")["total_eur"]
r1080 = cost_tracker.calculate_rework_cost([{"duration": 5}], ["luma"], model_tier="luma", resolution="1080p")["total_eur"]
print("   redo one scene: 720p %.3f EUR, 1080p %.3f EUR" % (r720, r1080))
check("I10 a 720p scene costs about a third of a 1080p one", 0.3 < r720 < 0.45 and 1.0 < r1080 < 1.2)
check("I11 the count leaves out the job being priced (never itself twice) and the record passes it", "def _get_rolling_monthly_job_count(exclude_job" in api
      and "jid == exclude_job" in api and "_get_rolling_monthly_job_count(exclude_job=job_id)" in api.split("def _record_actual_cost")[1][:1800])
check("I12 1, 2 and 9 other videos -> rent / 2, / 3, / 10 (no jump to the whole rent with one other video)",
      all(abs(cost_tracker.get_infra_cost_per_job(n) - cost_tracker.VPS_MONTHLY_EUR / (n + 1)) < 1e-9 for n in (1, 2, 9)))
# I13 (review of block 162): the count itself, run on a sample JOBS (the function's own source, no server started)
import re as _re
from datetime import datetime as _dt, timedelta as _td
_src = _re.search(r"^def _get_rolling_monthly_job_count\(.*?(?=^\S)", api, _re.S | _re.M).group(0)
_ns = {"JOBS": {"me": {"status": "done", "created_at": _dt.utcnow().isoformat()},
                "a": {"status": "done", "created_at": (_dt.utcnow() - _td(days=2)).isoformat()},
                "old": {"status": "done", "created_at": (_dt.utcnow() - _td(days=31)).isoformat()},
                "dr": {"status": "draft", "created_at": _dt.utcnow().isoformat()},
                "bad": {"status": "done", "created_at": "x"}}}
exec(_src, _ns)
check("I13 count: done in 30 days only, the job itself excluded, drafts/old/unreadable left out",
      _ns["_get_rolling_monthly_job_count"]() == 2 and _ns["_get_rolling_monthly_job_count"](exclude_job="me") == 1)
print(str(sum(res)) + "/" + str(len(res)))
sys.exit(0 if all(res) else 1)
