"""Legacy dispatcher: assign each visit to the first available crew."""
import json
import sys


def dispatch(req):
    routes, assigned = [], set()
    value = changes = peak = distance = 0
    travel = req['travel']
    for crew in sorted(req['crews'], key=lambda c: c['id']):
        start, end = crew['shift']
        now, site = start, crew['base']
        visits = []
        for j in req['jobs']:
            if j['id'] in assigned or len(visits) >= 5 or not set(j['skills']) <= set(crew['skills']):
                continue
            leg = travel[site][j['site']]
            for lo, hi in j['windows']:
                t = max(now + leg, lo)
                finish = t + j['duration']
                if finish <= hi and finish + travel[j['site']][crew['base']] <= end:
                    visits.append([j['id'], t])
                    assigned.add(j['id'])
                    value += j['value']
                    changes += j['preferred'] not in (None, crew['id'])
                    now, site = finish, j['site']
                    distance += leg
                    break
        back = travel[site][crew['base']]
        distance += back
        peak = max(peak, now + back - start)
        routes.append([crew['id'], visits, now + back])
    return dict(score=[value, len(assigned), changes, peak, distance], routes=routes,
                unserved=sorted(j['id'] for j in req['jobs'] if j['id'] not in assigned),
                essential=sorted(assigned))


json.dump([dispatch(r) for r in json.load(sys.stdin)], sys.stdout)
