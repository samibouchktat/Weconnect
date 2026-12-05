import sys
from urllib.request import urlopen

port = int(sys.argv[1])
with urlopen(f"http://127.0.0.1:{port}/health/ready", timeout=4) as response:
    if response.status != 200:
        sys.exit(1)
