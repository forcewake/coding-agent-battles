import json
import sys


def dispatch(req):
    travel = req['travel']
    crews = sorted(req['crews'], key=lambda c: c['id'])
    jobs = req['jobs']
    n = len(jobs)

    values = [job['value'] for job in jobs]
    subset_value = [0] * (1 << n)
    subset_count = [0] * (1 << n)
    for mask in range(1, 1 << n):
        bit = mask & -mask
        i = bit.bit_length() - 1
        rest = mask ^ bit
        subset_count[mask] = subset_count[rest] + 1
        subset_value[mask] = subset_value[rest] + values[i]

    def route_options(crew):
        crew_skills = set(crew['skills'])
        shift_start, shift_end = crew['shift']
        base = crew['base']
        eligible = [i for i, job in enumerate(jobs) if set(job['skills']) <= crew_skills]

        best = {}

        def visit(mask, site, now, outbound_distance, duty_visits, ids, visited_count):
            return_leg = travel[site][base]
            return_time = now + return_leg
            if return_time <= shift_end:
                duty = return_time - shift_start
                total_distance = outbound_distance + return_leg
                key = (duty, total_distance)
                seq = tuple(ids)
                route = {
                    'seq': seq,
                    'visits': tuple(duty_visits),
                    'return': return_time,
                    'duty': duty,
                    'distance': total_distance,
                }
                prior = best.get(mask)
                if prior is None:
                    best[mask] = {key: route}
                else:
                    old = prior.get(key)
                    if old is None or seq < old['seq']:
                        prior[key] = route

            if visited_count >= 5:
                return

            for i in eligible:
                bit = 1 << i
                if mask & bit:
                    continue
                job = jobs[i]
                leg = travel[site][job['site']]
                arrival = now + leg
                service_start = None
                finish = None
                for lo, hi in job['windows']:
                    start = max(arrival, lo)
                    candidate_finish = start + job['duration']
                    if candidate_finish <= hi:
                        if service_start is None or start < service_start:
                            service_start = start
                            finish = candidate_finish
                if service_start is None:
                    continue

                if finish + travel[job['site']][base] > shift_end:
                    continue

                visit(
                    mask | bit,
                    job['site'],
                    finish,
                    outbound_distance + leg,
                    duty_visits + ((job['id'], service_start),),
                    ids + (job['id'],),
                    visited_count + 1,
                )

        visit(0, base, shift_start, 0, (), (), 0)

        options = []
        for mask, routes_by_key in best.items():
            reassign = sum(
                1 for i in range(n)
                if (mask >> i) & 1
                and jobs[i]['preferred'] is not None
                and jobs[i]['preferred'] != crew['id']
            )
            for (duty, distance), route in routes_by_key.items():
                options.append({
                    'mask': mask,
                    'seq': route['seq'],
                    'visits': route['visits'],
                    'return': route['return'],
                    'duty': duty,
                    'distance': distance,
                    'reassign': reassign,
                })
        return options

    crew_options = [route_options(crew) for crew in crews]

    # plan = (reassignments, peak, travel, route_sequences, route_details)
    states = {0: (0, 0, 0, (), ())}

    for crew, options in zip(crews, crew_options):
        next_states = {}
        for served, plan in states.items():
            for option in options:
                if served & option['mask']:
                    continue
                new_mask = served | option['mask']
                reassign = plan[0] + option['reassign']
                peak = max(plan[1], option['duty'])
                distance = plan[2] + option['distance']
                sequences = plan[3] + (option['seq'],)
                details = plan[4] + ((crew['id'], option['visits'], option['return']),)

                candidate = (reassign, peak, distance, sequences, details)
                prior = next_states.get(new_mask)
                if prior is None or candidate[:4] < prior[:4]:
                    next_states[new_mask] = candidate
        states = next_states

    best_top3 = None
    for mask, plan in states.items():
        value = subset_value[mask]
        count = subset_count[mask]
        top3 = (value, count, plan[0])
        if best_top3 is None:
            best_top3 = top3
        elif (-top3[0], -top3[1], top3[2]) < (-best_top3[0], -best_top3[1], best_top3[2]):
            best_top3 = top3

    target_value, target_count, target_reassign = best_top3
    finalists = []
    for mask, plan in states.items():
        if (subset_value[mask], subset_count[mask], plan[0]) == (target_value, target_count, target_reassign):
            finalists.append((mask, plan))

    def route_key(item):
        _, plan = item
        return (plan[1], plan[2], plan[3])

    mask, best_plan = min(finalists, key=route_key)

    essential = []
    for i, job in enumerate(jobs):
        bit = 1 << i
        if all((candidate_mask & bit) != 0 for candidate_mask, _ in finalists):
            essential.append(job['id'])

    routes = []
    for crew_id, visits, return_time in best_plan[4]:
        routes.append([crew_id, [[job_id, start] for job_id, start in visits], return_time])

    unserved = sorted(job['id'] for i, job in enumerate(jobs) if not ((mask >> i) & 1))

    return {
        'score': [target_value, target_count, target_reassign, best_plan[1], best_plan[2]],
        'routes': routes,
        'unserved': unserved,
        'essential': sorted(essential),
    }


json.dump([dispatch(req) for req in json.load(sys.stdin)], sys.stdout)
