import os
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
from sqlalchemy import text, select
from sqlalchemy.engine import make_url
from .models import Asset

def database_url(raw: str):
    """Accept the URL a host hands out (postgres://, postgresql://, ?sslmode=...)
    and adapt it to the async asyncpg driver this app uses."""
    url = make_url(raw.strip())
    if url.drivername in ('postgres', 'postgresql', 'postgresql+psycopg', 'postgresql+psycopg2'):
        url = url.set(drivername='postgresql+asyncpg')
    query = dict(url.query)
    sslmode = query.pop('sslmode', None)
    query.pop('channel_binding', None)  # libpq-only; asyncpg rejects it
    if sslmode and 'ssl' not in query:
        query['ssl'] = sslmode
    return url.set(query=query)

engine = create_async_engine(database_url(os.environ.get('DATABASE_URL', 'postgresql+asyncpg://markup:markup@localhost:5432/markup')), pool_pre_ping=True)
Session = async_sessionmaker(engine, expire_on_commit=False)

async def scope(session, tenant_id, actor):
    await session.execute(text("SELECT set_config('app.tenant_id', :tenant, true), set_config('app.actor', :actor, true)"), {'tenant':str(tenant_id),'actor':actor})

class AssetRepository:
    def __init__(self, session): self.session = session
    async def list(self): return (await self.session.scalars(select(Asset).order_by(Asset.name).limit(500))).all()
    async def get(self, id): return await self.session.get(Asset, id)
    async def create(self, tenant_id, data):
        asset = Asset(tenant_id=tenant_id, **data)
        self.session.add(asset)
        await self.session.flush()
        return asset
