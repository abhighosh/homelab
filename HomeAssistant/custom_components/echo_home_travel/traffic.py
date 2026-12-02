"""Conservative traffic comparison: only compare the same named road route."""
def add_traffic_comparison(routes, baseline):
    for route in routes:
        route.update(traffic_level='unknown', delay_minutes=None)
        matches = [b for b in baseline if b.get('name') == route.get('name')
                   and b.get('street_names') == route.get('street_names')
                   and abs(b.get('distance', 0) - route.get('distance', 0)) < 0.25
                   and b.get('duration', 0) > 0]
        if not matches:
            continue
        normal = min(b['duration'] for b in matches)
        delay = max(0, route['duration'] - normal)
        route['delay_minutes'] = round(delay, 1)
        route['traffic_level'] = ('heavy' if delay >= max(10, normal * .35)
                                  else 'moderate' if delay >= max(5, normal * .20)
                                  else 'clear')
    return routes
