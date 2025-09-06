import requests

# Get the OpenAPI spec
response = requests.get("http://localhost:8000/openapi.json")
if response.status_code == 200:
    spec = response.json()
    paths = spec.get("paths", {})
    
    print("Available API endpoints:")
    print("="*50)
    
    # Group by prefix
    endpoints = {}
    for path in sorted(paths.keys()):
        prefix = path.split('/')[1] if len(path.split('/')) > 1 else 'root'
        if prefix not in endpoints:
            endpoints[prefix] = []
        endpoints[prefix].append(path)
    
    for prefix, paths_list in sorted(endpoints.items()):
        print(f"\n[{prefix}]")
        for path in paths_list[:10]:  # Limit to first 10 per group
            print(f"  {path}")
        if len(paths_list) > 10:
            print(f"  ... and {len(paths_list) - 10} more")
else:
    print(f"Failed to get API spec: {response.status_code}")