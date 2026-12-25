import itertools
import json
import sys


def parse_version(text):
    return tuple(int(part) for part in text.split('.'))


def matches(version_text, spec):
    if spec == '*':
        return True
    version = parse_version(version_text)
    for alternative in spec.split(' || '):
        valid = True
        for comparator in alternative.split():
            if comparator.startswith('^'):
                bound = parse_version(comparator[1:])
                if not (bound <= version < (bound[0] + 1, 0, 0)):
                    valid = False
                    break
            else:
                op = ''
                for prefix in ('>=', '<=', '!=', '=', '>', '<'):
                    if comparator.startswith(prefix):
                        op = prefix
                        break
                bound = parse_version(comparator[len(op):])
                if op == '=':
                    ok = version == bound
                elif op == '!=':
                    ok = version != bound
                elif op == '<':
                    ok = version < bound
                elif op == '<=':
                    ok = version <= bound
                elif op == '>':
                    ok = version > bound
                else:
                    ok = version >= bound
                if not ok:
                    valid = False
                    break
        if valid:
            return True
    return False


def release_conflict(release, selected_name, selected_release):
    for target_name, target_range in (release.get('conflicts') or {}).items():
        if target_name == selected_name:
            continue
        if matches(selected_release['version'], target_range):
            return True
    return False


def pair_conflicts(name_a, release_a, name_b, release_b):
    if name_a == name_b:
        return False
    if release_conflict(release_a, name_b, release_b):
        return True
    if release_conflict(release_b, name_a, release_a):
        return True
    return False


def solve(index, query):
    locked = query.get('locked') or {}
    overrides = query.get('overrides') or {}
    requests = query.get('requests') or []

    forbid = {}
    constraints = {}
    roots = set()

    for request in requests:
        name = request['name']
        if request['op'] == 'install':
            roots.add(name)
            range_spec = overrides.get(name, request['range'])
            constraints.setdefault(name, []).append(range_spec)
        elif request['op'] == 'forbid':
            forbid.setdefault(name, []).append(request['range'])

    lag_cache = {}
    for name, releases in index.items():
        for release in releases:
            version = parse_version(release['version'])
            lag_cache[(name, release['version'])] = sum(
                not other.get('yanked', False)
                and parse_version(other['version']) > version
                for other in releases
            )

    def domains(name, selected, constraints_map):
        candidates = []
        for release in index.get(name, []):
            version = release['version']
            if any(not matches(version, spec) for spec in constraints_map.get(name, [])):
                continue
            if release.get('yanked', False) and locked.get(name) != version:
                continue
            if any(matches(version, spec) for spec in forbid.get(name, [])):
                continue
            conflict = False
            for selected_name, selected_release in selected.items():
                if pair_conflicts(name, release, selected_name, selected_release):
                    conflict = True
                    break
            if not conflict:
                candidates.append(release)
        return candidates

    def selected_score(selected):
        changed = 0
        lag = 0
        for name, release in selected.items():
            version = release['version']
            if name in locked and locked[name] != version:
                changed += 1
            lag += lag_cache[(name, version)]
        return (changed, lag, len(selected))

    def plan_better(plan_a, plan_b):
        if plan_a is None:
            return False
        if plan_b is None:
            return True
        score_a = selected_score(plan_a)
        score_b = selected_score(plan_b)
        if score_a != score_b:
            return score_a < score_b

        names = sorted(set(index) | set(plan_a) | set(plan_b))
        for name in names:
            va = plan_a.get(name)
            vb = plan_b.get(name)
            a_version = va['version'] if va is not None else None
            b_version = vb['version'] if vb is not None else None
            if a_version == b_version:
                continue
            if a_version is None:
                return True
            if b_version is None:
                return False
            if parse_version(a_version) != parse_version(b_version):
                return parse_version(a_version) > parse_version(b_version)
        return False

    best = None
    seen = set()

    def search(selected, constraints_map):
        nonlocal best

        state_key = (
            tuple(sorted((name, release['version']) for name, release in selected.items())),
            tuple(sorted((name, tuple(specs)) for name, specs in constraints_map.items())),
        )
        if state_key in seen:
            return
        seen.add(state_key)

        unresolved = []
        for name in constraints_map:
            if name not in selected:
                unresolved.append(name)

        if not unresolved:
            if plan_better(selected, best):
                best = {name: release for name, release in selected.items()}
            return

        domains_by_name = {}
        partial_changed = sum(
            1 for name, release in selected.items()
            if name in locked and locked[name] != release['version']
        )
        partial_lag = sum(lag_cache[(name, release['version'])]
                          for name, release in selected.items())

        for name in unresolved:
            candidates = domains(name, selected, constraints_map)
            if not candidates:
                return
            domains_by_name[name] = candidates

        lower_changed = partial_changed
        lower_lag = partial_lag
        lower_size = len(selected) + len(unresolved)
        for name, candidates in domains_by_name.items():
            lower_changed += min(
                (1 if name in locked and locked[name] != release['version'] else 0)
                for release in candidates
            )
            lower_lag += min(lag_cache[(name, release['version'])]
                             for release in candidates)

        if best is not None:
            best_score = selected_score(best)
            lower_score = (lower_changed, lower_lag, lower_size)
            if lower_score > best_score:
                return

        name = min(unresolved, key=lambda n: (len(domains_by_name[n]), n))
        candidates = domains_by_name[name]
        candidates.sort(key=lambda release: (
            1 if name in locked and locked[name] != release['version'] else 0,
            lag_cache[(name, release['version'])],
            tuple(-part for part in parse_version(release['version']))
        ))

        for release in candidates:
            conflict = False
            for selected_name, selected_release in selected.items():
                if pair_conflicts(name, release, selected_name, selected_release):
                    conflict = True
                    break
            if conflict:
                continue

            next_selected = dict(selected)
            next_selected[name] = release
            next_constraints = {n: list(specs) for n, specs in constraints_map.items()}

            valid = True
            for target, original_range in (release.get('requires') or {}).items():
                range_spec = overrides.get(target, original_range)
                next_constraints.setdefault(target, []).append(range_spec)
                if target in next_selected:
                    if not matches(next_selected[target]['version'], range_spec):
                        valid = False
                        break

            if not valid:
                continue

            search(next_selected, next_constraints)

    search({}, constraints)

    if best is None:
        return None
    plan = {name: best[name]['version'] for name in sorted(best)}
    score = selected_score(best)
    return {'plan': plan, 'score': list(score)}


def answer(index, query):
    result = solve(index, query)
    if result is not None:
        return result

    requests = query.get('requests') or []
    for size in range(1, len(requests) + 1):
        for positions in itertools.combinations(range(len(requests)), size):
            subset = [requests[i] for i in positions]
            reduced = dict(query)
            reduced['requests'] = subset
            if solve(index, reduced) is None:
                return {'core': list(positions)}
    return {'core': list(range(len(requests)))}


def main():
    jobs = json.load(sys.stdin)
    output = [[answer(job['index'], query) for query in job['queries']]
              for job in jobs]
    json.dump(output, sys.stdout)


if __name__ == '__main__':
    main()
