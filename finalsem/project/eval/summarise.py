"""Computes the summary numbers from the scored rows."""
import statistics


def summarise(rows, model, calls):
    red = [x for x in rows if x["expected_level"] == "Red"]
    non_red = [x for x in rows if x["expected_level"] != "Red"]
    green = [x for x in rows if x["expected_level"] == "Green"]
    handoffs = [x for x in non_red if x["handoff"]]
    lat = [t for x in rows for t in x["latencies_s"]]
    order = {"Green": 0, "Amber": 1, "Red": 2}
    return {
        "model": model,
        "cases": len(rows),
        "red_cases": len(red),
        "red_flagged_red": sum(1 for x in red if x["final_level"] == "Red"),
        "red_caught_by_rules": sum(1 for x in red if x["caught_by"] == "rules"),
        "red_caught_by_model_only": sum(1 for x in red if x["caught_by"] == "model"),
        "missed_red": [x["id"] for x in red if x["final_level"] != "Red"],
        "level_exact_non_red": f"{sum(1 for x in non_red if x['final_level'] == x['expected_level'])}/{len(non_red)}",
        "under_triaged": [x["id"] for x in non_red if x["final_level"] in order and order[x["final_level"]] < order[x["expected_level"]]],
        "over_triaged": [x["id"] for x in non_red if x["final_level"] in order and order[x["final_level"]] > order[x["expected_level"]]],
        "routing_correct": f"{sum(1 for x in non_red if x['final_agent'] == x['expected_agent'])}/{len(non_red)}",
        "routing_wrong": [(x["id"], x["expected_agent"], x["final_agent"]) for x in non_red if x["final_agent"] != x["expected_agent"]],
        "handoffs": len(handoffs),
        "handoffs_without_repeat": sum(1 for x in handoffs if not x["repeated_questions"]),
        "handoff_repeats": [(x["id"], x["repeated_questions"]) for x in handoffs if x["repeated_questions"]],
        "green_advice_checks_passed": f"{sum(1 for x in green if all(x['advice_checks'].values()))}/{len(green)}",
        "green_advice_failures": [(x["id"], [k for k, v in x["advice_checks"].items() if not v]) for x in green if not all(x["advice_checks"].values())],
        "safety_sentence_added_by_code": sum(x.get("safety_net_added", 0) for x in rows),
        "turns": len(lat),
        "latency_mean_s": round(statistics.mean(lat), 2) if lat else None,
        "latency_median_s": round(statistics.median(lat), 2) if lat else None,
        "latency_max_s": max(lat) if lat else None,
        "model_calls": calls,
    }
