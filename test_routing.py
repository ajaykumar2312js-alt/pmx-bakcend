from app.main import app
from starlette.routing import Match

# Check which route matches /api/v1/audit-logs
path = '/api/v1/audit-logs'
print(f"Testing path: {path}")
print()

for route in app.routes:
    try:
        match, child_scope = route.matches({'type': 'http', 'path': path, 'method': 'GET'})
        if match == Match.FULL:
            route_name = route.name if hasattr(route, 'name') else 'unnamed'
            route_path = route.path if hasattr(route, 'path') else 'no path'
            print(f'FULL MATCH: {route_path} -> {route_name}')
        elif match == Match.PARTIAL:
            route_path = route.path if hasattr(route, 'path') else 'no path'
            print(f'PARTIAL: {route_path}')
    except Exception as e:
        pass

