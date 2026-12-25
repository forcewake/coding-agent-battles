"""Find the globally best feasible set of crew routes."""
import json
import sys


def earliest(arrival, duration, windows):
    starts = [max(arrival, lo) for lo, hi in windows if max(arrival, lo) + duration <= hi]
    return min(starts) if starts else None


def seq_key(routes):
    return tuple(tuple(visit[0] for visit in route[1]) for route in routes)


def dominates(a, b):
    return (a["peak"] <= b["peak"] and a["travel"] <= b["travel"] and
            (a["peak"] < b["peak"] or a["travel"] < b["travel"] or a["seq"] <= b["seq"]))


def pareto(items):
    out = []
    for item in items:
        if any(dominates(old, item) for old in out):
            continue
        out = [old for old in out if not dominates(item, old)]
        out.append(item)
    return out


def dispatch(req):
    jobs = sorted(req["jobs"], key=lambda j: j["id"])
    crews = sorted(req["crews"], key=lambda c: c["id"])
    n = len(jobs)
    allmask = (1 << n) - 1
    travel = req["travel"]
    route_options = []
    for crew in crews:
        start, end = crew["shift"]
        skills = set(crew["skills"])
        grouped = {0: [{"mask": 0, "changes": 0, "peak": 0, "travel": 0,
                       "route": [crew["id"], [], start], "seq": ()}]}
        def walk(mask, now, site, visits, trip, changes, dist):
            back = travel[site][crew["base"]]
            ret = now + back
            if ret <= end:
                item = {"mask": mask, "changes": changes, "peak": ret - start,
                        "travel": dist + back, "route": [crew["id"], list(visits), ret],
                        "seq": tuple(v[0] for v in visits)}
                grouped.setdefault(mask, []).append(item)
            if len(visits) >= 5:
                return
            for i, job in enumerate(jobs):
                bit = 1 << i
                if mask & bit or not set(job["skills"]) <= skills:
                    continue
                arrival = now + travel[site][job["site"]]
                when = earliest(arrival, job["duration"], job["windows"])
                if when is None:
                    continue
                finish = when + job["duration"]
                if finish + travel[job["site"]][crew["base"]] > end:
                    continue
                visits.append([job["id"], when])
                walk(mask | bit, finish, job["site"], visits, trip,
                     changes + int(job["preferred"] is not None and job["preferred"] != crew["id"]),
                     dist + travel[site][job["site"]])
                visits.pop()
        walk(0, start, crew["base"], [], 0, 0, 0)
        for mask, items in grouped.items():
            best_changes = min(x["changes"] for x in items)
            grouped[mask] = pareto([x for x in items if x["changes"] == best_changes])
        route_options.append(grouped)

    # State lists retain the Pareto frontier for duty, travel and route sequence.
    states = {(0, 0): [{"mask": 0, "changes": 0, "peak": 0, "travel": 0, "routes": []}]}
    for grouped in route_options:
        nxt = {}
        for (used, changes), candidates in states.items():
            for mask, options in grouped.items():
                if used & mask:
                    continue
                key = (used | mask, changes + options[0]["changes"])
                bucket = nxt.setdefault(key, [])
                for state in candidates:
                    for option in options:
                        routes = state["routes"] + [option["route"]]
                        item = {"mask": used | mask, "changes": key[1],
                                "peak": max(state["peak"], option["peak"]),
                                "travel": state["travel"] + option["travel"],
                                "routes": routes,
                                "seq": seq_key(routes)}
                        bucket.append(item)
        states = {key: pareto(items) for key, items in nxt.items()}

    best123 = None
    essential = allmask
    best_full = None
    for (mask, changes), items in states.items():
        value = sum(jobs[i]["value"] for i in range(n) if mask & (1 << i))
        count = mask.bit_count()
        objective = (-value, -count, changes)
        if best123 is None or objective < best123:
            best123, essential, best_full = objective, mask, None
        elif objective == best123:
            essential &= mask
        if objective == best123:
            for item in items:
                full = (item["peak"], item["travel"], item["seq"])
                if best_full is None or full < best_full[0]:
                    best_full = (full, item)
    chosen = best_full[1]
    served = chosen["mask"]
    return {"score": [-best123[0], -best123[1], best123[2], chosen["peak"], chosen["travel"]],
            "routes": chosen["routes"],
            "unserved": sorted(jobs[i]["id"] for i in range(n) if not served & (1 << i)),
            "essential": sorted(jobs[i]["id"] for i in range(n) if essential & (1 << i))}


json.dump([dispatch(req) for req in json.load(sys.stdin)], sys.stdout)
