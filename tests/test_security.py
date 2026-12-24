"""Run with: python -m unittest discover -s tests"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# whisper pulls in torch and the fonts folder only exists in the Docker image.
# Neither matters here, so both are stubbed when missing.
PROBE = """
import os, sys
from unittest.mock import MagicMock
if not os.path.isdir('/usr/share/fonts/custom'):
    listdir = os.listdir
    os.listdir = lambda path='.': [] if path == '/usr/share/fonts/custom' else listdir(path)
try:
    import whisper
except ImportError:
    sys.modules['whisper'] = sys.modules['whisper.utils'] = MagicMock()
from app import app
client = app.test_client()
key = {'X-API-Key': 'chave-de-teste'}
print('AUTH', client.get('/v1/toolkit/authenticate', headers=key).status_code)
print('NOKEY', client.post('/v1/code/execute/python', json={'code': 'return 6 * 7'}).status_code)
res = client.post('/v1/code/execute/python', json={'code': 'return 6 * 7'}, headers=key)
print('EXEC', res.status_code, '42' in res.get_data(as_text=True))
"""


def boot(**env):
    with tempfile.TemporaryDirectory() as storage:
        clean = {k: v for k, v in os.environ.items() if k not in ('API_KEY', 'ENABLE_PYTHON_EXECUTION')}
        return subprocess.run(
            [sys.executable, '-c', PROBE], cwd=ROOT, capture_output=True, text=True, timeout=120,
            env={**clean, 'LOCAL_STORAGE_PATH': storage, **env},
        )


class PythonExecutionRoute(unittest.TestCase):
    def test_disabled_by_default(self):
        for env in ({}, {'ENABLE_PYTHON_EXECUTION': ''}, {'ENABLE_PYTHON_EXECUTION': 'false'}):
            with self.subTest(env):
                result = boot(API_KEY='chave-de-teste', **env)
                self.assertIn('AUTH 200', result.stdout, result.stderr)
                self.assertIn('EXEC 404', result.stdout)

    def test_enabled_only_by_explicit_variable(self):
        result = boot(API_KEY='chave-de-teste', ENABLE_PYTHON_EXECUTION='true')
        self.assertIn('NOKEY 401', result.stdout, result.stderr)
        self.assertIn('EXEC 200 True', result.stdout)


class ApiKey(unittest.TestCase):
    def test_refuses_missing_and_example_keys(self):
        for key in ('', 'your_api_key', 'your_api_key_here', 'Test123', 'test123'):
            with self.subTest(key):
                result = boot(API_KEY=key)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('ValueError: API_KEY', result.stderr)


if __name__ == '__main__':
    unittest.main()
