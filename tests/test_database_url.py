import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'apps/api'))
from app.repository import database_url

class DatabaseUrlTests(unittest.TestCase):
    def test_host_supplied_urls_use_asyncpg(self):
        for raw in ['postgres://u:p@h/db', 'postgresql://u:p@h/db', 'postgresql+psycopg://u:p@h/db', 'postgresql+psycopg2://u:p@h/db']:
            self.assertEqual(database_url(raw).drivername, 'postgresql+asyncpg', raw)

    def test_libpq_ssl_parameters_are_translated(self):
        url = database_url('postgresql://u:p@ep-x.neon.tech/db?sslmode=require&channel_binding=require')
        self.assertEqual(dict(url.query), {'ssl': 'require'})

    def test_asyncpg_url_is_unchanged(self):
        raw = 'postgresql+asyncpg://u:p@h:5432/db?ssl=require'
        self.assertEqual(database_url(raw).render_as_string(hide_password=False), raw)

if __name__ == '__main__': unittest.main()
