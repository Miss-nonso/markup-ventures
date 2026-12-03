import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'apps/api'))
from app import demo_data
from app.metrics import condition

class FakeSession:
    def __init__(self, last=None): self.assets = {}; self.last = last
    async def execute(self, *args, **kwargs): pass
    async def get(self, model, id): return self.assets.get(id)
    def add(self, asset): self.assets[asset.id] = asset
    async def flush(self): pass
    async def scalar(self, query): return self.last

class DemoDataTests(unittest.IsolatedAsyncioTestCase):
    async def fill(self, session, now):
        calls = []
        async def record(s, tenant, device, at, metrics): calls.append((device, at, metrics)); return True
        with patch.object(demo_data, 'record_reading', record):
            created = await demo_data.fill_sample_fleet(session, demo_data.DEMO_TENANT, now)
        return created, calls

    async def test_empty_tenant_gets_full_day_of_readings(self):
        now = datetime(2026, 12, 3, 10, 47, tzinfo=timezone.utc)
        created, calls = await self.fill(FakeSession(), now)
        self.assertEqual(created, 5)
        self.assertEqual(len(calls), 5 * 49)
        times = sorted({at for _, at, _ in calls})
        self.assertEqual(times[-1], datetime(2026, 12, 3, 10, 30, tzinfo=timezone.utc))
        self.assertEqual(times[0], datetime(2026, 12, 2, 10, 30, tzinfo=timezone.utc))
        self.assertTrue(any(condition('temperature', m['temperature'], {}) != 'good' for _, _, m in calls))

    async def test_top_up_only_adds_missing_points(self):
        now = datetime(2026, 12, 3, 10, 47, tzinfo=timezone.utc)
        session = FakeSession(last=datetime(2026, 12, 3, 9, 30, tzinfo=timezone.utc))
        await self.fill(session, now)
        _, calls = await self.fill(session, now)
        self.assertEqual({at for _, at, _ in calls}, {datetime(2026, 12, 3, 10, 0, tzinfo=timezone.utc), datetime(2026, 12, 3, 10, 30, tzinfo=timezone.utc)})

    async def test_unaligned_legacy_reading_does_not_duplicate(self):
        now = datetime(2026, 12, 3, 10, 47, tzinfo=timezone.utc)
        _, calls = await self.fill(FakeSession(last=datetime(2026, 12, 3, 10, 12, tzinfo=timezone.utc)), now)
        self.assertEqual({at for _, at, _ in calls}, {datetime(2026, 12, 3, 10, 30, tzinfo=timezone.utc)})

if __name__ == '__main__': unittest.main()
