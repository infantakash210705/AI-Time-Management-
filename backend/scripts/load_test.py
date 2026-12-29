"""Concurrent read load test. Usage: python scripts/load_test.py http://localhost:8000 [users] [requests]
Only run it against a server you own."""
import asyncio
import statistics
import sys
import time

import httpx

PATHS = ["/api/health", "/api/auth/me", "/api/tasks", "/api/notifications/unread-count"]


async def main(base: str, users: int, total: int) -> None:
    async with httpx.AsyncClient(base_url=base, timeout=30, limits=httpx.Limits(max_connections=users)) as c:
        r = await c.post("/api/auth/login", json={"email": "arjun@timeai.dev", "password": "Demo@1234"})
        r.raise_for_status()
        c.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
        lat, errors, sem = [], 0, asyncio.Semaphore(users)

        async def one(i: int) -> None:
            nonlocal errors
            async with sem:
                t = time.perf_counter()
                try:
                    ok = (await c.get(PATHS[i % len(PATHS)])).status_code == 200
                except httpx.HTTPError:
                    ok = False
                lat.append((time.perf_counter() - t) * 1000)
                errors += not ok

        t0 = time.perf_counter()
        await asyncio.gather(*(one(i) for i in range(total)))
        secs = time.perf_counter() - t0
    q = statistics.quantiles(lat, n=100)
    print(f"| {users} | {total} | {total / secs:.0f} | {q[49]:.0f} | {q[94]:.0f} | {q[98]:.0f} | {errors} |")


if __name__ == "__main__":
    a = sys.argv[1:]
    asyncio.run(main(a[0] if a else "http://localhost:8000", int(a[1]) if len(a) > 1 else 20, int(a[2]) if len(a) > 2 else 1000))
