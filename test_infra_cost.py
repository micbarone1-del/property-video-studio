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
check("I4 backend maths: 4 jobs -> monthly cost / 4", abs(cost_tracker.get_infra_cost_per_job(4) - cost_tracker.VPS_MONTHLY_EUR / 4) < 1e-9)
check("I5 no job yet -> the documented fallback", abs(cost_tracker.get_infra_cost_per_job(0) - cost_tracker.VPS_MONTHLY_EUR / cost_tracker.MONTHLY_JOBS_DEFAULT) < 1e-9)
# 2026-12-03 (block 159): the ACTUAL cost uses the same rolling count as the estimate (was a fixed 34.79/20 = 1.74 EUR)
sc = [{"duration": 5}] * 6
a35 = cost_tracker.calculate_actual_cost(sc, ["luma"] * 6, [], model_tier="luma", actual_monthly_jobs=35)
e35 = cost_tracker.estimate_job_cost(sc, model_tier="luma", actual_monthly_jobs=35)
check("I6 actual infra = estimate infra = monthly cost / 35", abs(a35["infra_eur"] - cost_tracker.VPS_MONTHLY_EUR / 35) < 1e-9 and abs(a35["infra_eur"] - e35["infra_eur"]) < 1e-9)
check("I7 no fixed constant left; _record_actual_cost passes the rolling count", not hasattr(cost_tracker, "INFRA_COST_PER_JOB")
      and "actual_monthly_jobs=_get_rolling_monthly_job_count()" in api.split("def _record_actual_cost")[1][:1800])
check("I8 the formatted cost carries its server share (used by the daily cap)", cost_tracker.format_cost_display(a35)["infra_eur"] == round(cost_tracker.VPS_MONTHLY_EUR / 35, 4))
import importlib, types
src = open("api_server.py").read().split("def _redo_scene_eur")[1][:700]
check("I9 redo price = calculate_rework_cost (the function of a real rework)", "one_scene_rework_eur(" in src
      and abs(cost_tracker.one_scene_rework_eur("luma", "720p") - cost_tracker.calculate_rework_cost([{"duration": 5}], ["luma"], model_tier="luma", resolution="720p")["total_eur"]) < 1e-12)
r720 = cost_tracker.calculate_rework_cost([{"duration": 5}], ["luma"], model_tier="luma", resolution="720p")["total_eur"]
r1080 = cost_tracker.calculate_rework_cost([{"duration": 5}], ["luma"], model_tier="luma", resolution="1080p")["total_eur"]
print("   redo one scene: 720p %.3f EUR, 1080p %.3f EUR" % (r720, r1080))
check("I10 a 720p scene costs about a third of a 1080p one", 0.3 < r720 < 0.45 and 1.0 < r1080 < 1.2)
print(str(sum(res)) + "/" + str(len(res)))
sys.exit(0 if all(res) else 1)
