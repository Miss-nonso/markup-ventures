"""Sample fleet for the hosted demo, stored in PostgreSQL like any other data.

Readings sit on a fixed 30-minute grid and are a pure function of their
timestamp, so every top-up continues the same curves and never duplicates a
point. The feeder fills the last 24 hours on startup (also after a free-tier
host wakes from sleep) and then adds each new slot as it comes due.
"""
import asyncio
import math
from datetime import datetime, timedelta, timezone
from uuid import UUID, NAMESPACE_URL, uuid5
import structlog
from sqlalchemy import func, select, text
from .models import Asset, Reading
from .operations import record_reading
from .repository import Session, scope

DEMO_TENANT = UUID('11111111-1111-4111-8111-111111111111')
STEP = timedelta(minutes=30)
WINDOW = timedelta(hours=24)
FEED_INTERVAL_SECONDS = 300
FLEET = [
    ('Hydraulic Pump A1', 'Houston Plant', 'Pump'),
    ('Air Compressor B2', 'Berlin Facility', 'Compressor'),
    ('Wind Turbine T8', 'Rotterdam Hub', 'Turbine'),
    ('Conveyor Motor C3', 'Singapore Plant', 'Motor'),
    ('Backup Generator G6', 'Houston Plant', 'Generator'),
]
SLOTS_PER_CYCLE = 1440  # 30 days; counters reset as if after a service


def sample_id(tenant_id, index):
    # Same ids as the original "Load sample fleet" button, so existing rows are reused.
    return uuid5(NAMESPACE_URL, f'markup:{tenant_id}:sample:{index}')


def floor_slot(moment):
    epoch = int(moment.timestamp())
    return datetime.fromtimestamp(epoch - epoch % int(STEP.total_seconds()), timezone.utc)


def sample_metrics(index, at):
    k = int(at.timestamp() // STEP.total_seconds())
    cycle = k % SLOTS_PER_CYCLE
    values = {
        'temperature': round(62 + index * 4 + math.sin(k * .4) * 5, 2),
        'pressure': round(42 + index * 3 + math.sin(k * .3) * 4, 2),
        'vibration': round(2 + index * .7 + math.sin(k * .5) * .6, 2),
        'humidity': round(45 + math.sin(k * .2) * 10, 2),
        'power_kw': round(12 + index * 8 + math.sin(k * .3) * 2, 2),
        'energy_kwh': round(1200 + index * 400 + cycle * 3, 2),
        'voltage': round(230 + math.sin(k * .5) * 3, 2),
        'current_a': round(30 + index * 5 + math.sin(k * .4) * 2, 2),
        'rpm': round(1400 + index * 60 + math.sin(k * .3) * 40, 2),
        'flow_lpm': round(80 + index * 12 + math.sin(k * .2) * 5, 2),
        'runtime_hours': round(2500 + index * 100 + cycle * .5, 2),
        'efficiency_pct': round(91 - index + math.sin(k * .2) * 2, 2),
    }
    if index == 3 and k % 16 == 0:  # the conveyor motor overheats every 8 hours
        values.update(temperature=92.4, vibration=9.2)
    return values


async def fill_sample_fleet(session, tenant_id, now=None):
    """Create missing sample assets and add readings for any empty slots in the
    last 24 hours. Returns the number of assets created. Caller sets the scope."""
    now = now or datetime.now(timezone.utc)
    newest = floor_slot(now)
    await session.execute(text('SELECT pg_advisory_xact_lock(hashtext(:key))'), {'key': str(tenant_id) + ':sample'})
    created = 0
    for index, (name, site, kind) in enumerate(FLEET):
        asset_id = sample_id(tenant_id, index)
        if not await session.get(Asset, asset_id):
            session.add(Asset(id=asset_id, tenant_id=tenant_id, name=name, kind='machine', reported={}, desired={
                'site': site, 'equipment_type': kind, 'firmware': 'v2.8.1', 'data_source': 'sample',
                'maintenance_due': (now + timedelta(days=index + 1)).date().isoformat(),
                'maintenance_status': 'Scheduled', 'maintenance_note': 'Inspect and service equipment'}))
            await session.flush()
            created += 1
        last = await session.scalar(select(func.max(Reading.timestamp)).where(Reading.device_id == asset_id))
        at = newest - WINDOW
        if last is not None and last >= at:
            at = floor_slot(last) + STEP
        while at <= newest:
            await record_reading(session, tenant_id, asset_id, at, sample_metrics(index, at))
            at += STEP
    return created


async def run_demo_feeder():
    log = structlog.get_logger()
    from .platform import publish
    while True:
        try:
            async with Session.begin() as session:
                await scope(session, DEMO_TENANT, 'demo-feeder')
                created = await fill_sample_fleet(session, DEMO_TENANT)
            await publish(DEMO_TENANT)
            if created:
                log.info('demo_fleet_created', assets=created)
            await asyncio.sleep(FEED_INTERVAL_SECONDS)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            log.error('demo_feeder_failed', error=str(exc))
            await asyncio.sleep(60)
