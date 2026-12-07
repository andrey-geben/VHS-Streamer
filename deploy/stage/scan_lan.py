import socket
from concurrent.futures import ThreadPoolExecutor


def probe(host, port, timeout=0.35):
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return host, port
    except OSError:
        return None


targets = [(f"192.168.1.{index}", port) for index in range(1, 255) for port in (8100, 22)]
found = []
with ThreadPoolExecutor(max_workers=128) as pool:
    for result in pool.map(lambda args: probe(*args), targets):
        if result:
            found.append(result)

for host, port in sorted(found):
    print(host, port)
print("total:", len(found))
