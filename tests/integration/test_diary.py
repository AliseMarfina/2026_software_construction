import json
import os
import time
import unittest
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

BASE = os.environ.get('BASE_URL', 'http://127.0.0.1:8082').rstrip('/')


def api(path, expected=200, method='GET', body=None, token=None):
    headers = {'Content-Type': 'application/json'}
    if token:
        headers['Authorization'] = 'Bearer ' + token
    req = Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                  headers=headers, method=method)
    try:
        response = urlopen(req, timeout=10)
    except HTTPError as error:
        response = error
    with response:
        status = response.code
        raw = response.read().decode()
    if status != expected:
        raise AssertionError(f'{method} {path}: expected {expected}, got {status}: {raw[:300]}')
    return json.loads(raw) if raw else None


class DiaryIntegrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        deadline = time.monotonic() + 240
        while time.monotonic() < deadline:
            try:
                api('/api/diary/day?date=2026-01-01', expected=401)
                return
            except (URLError, TimeoutError, ConnectionError):
                time.sleep(2)
        raise RuntimeError('Backend did not start within 240 seconds')

    def test_user_can_manage_diary_and_other_user_cannot_access_it(self):
        suffix = uuid.uuid4().hex
        password = 'Integration-test-password'

        def account(label):
            credentials = {'email': f'{label}-{suffix}@example.test', 'password': password}
            registered = api('/api/auth/register', 201, 'POST', credentials)
            self.assertEqual(credentials['email'], registered['email'])
            session = api('/api/auth/login', method='POST', body=credentials)
            self.assertTrue(session['accessToken'])
            return session['accessToken']

        token = account('owner')
        other = account('other')
        product = api('/api/products/custom', 201, 'POST', {
            'name': 'Integration product', 'kcalPer100g': 200,
            'proteinPer100g': 10, 'fatPer100g': 8, 'carbsPer100g': 22,
        }, token)
        entry = api('/api/diary', 201, 'POST', {
            'productId': product['id'], 'grams': 150, 'mealType': 'lunch',
            'eatenAt': '2026-06-15T12:00:00+03:00',
        }, token)
        self.assertEqual('Integration product', entry['productName'])
        self.assertEqual('lunch', entry['mealType'])
        for field, expected in {'grams': 150, 'kcal': 300, 'protein': 15, 'fat': 12, 'carbs': 33}.items():
            self.assertEqual(expected, entry[field], field)

        day = api('/api/diary/day?date=2026-06-15', token=token)
        self.assertEqual([entry['id']], [item['id'] for item in day['entries']])
        for field, expected in {'totalKcal': 300, 'totalProtein': 15, 'totalFat': 12, 'totalCarbs': 33}.items():
            self.assertEqual(expected, day[field], field)
        stats = api('/api/diary/stats?from=2026-06-14&to=2026-06-15', token=token)
        self.assertEqual(2, len(stats['days']))
        self.assertTrue(stats['days'][0]['noData'])
        self.assertEqual(300, stats['days'][1]['kcal'])
        self.assertEqual(300, stats['average']['kcal'])

        self.assertEqual([], api('/api/diary/day?date=2026-06-15', token=other)['entries'])
        # Ownership is enforced by the real backend, not a mock.
        api(f"/api/diary/{entry['id']}", 403, 'DELETE', token=other)
        self.assertEqual(1, len(api('/api/diary/day?date=2026-06-15', token=token)['entries']))
        api(f"/api/diary/{entry['id']}", 204, 'DELETE', token=token)
        empty = api('/api/diary/day?date=2026-06-15', token=token)
        self.assertEqual([], empty['entries'])
        self.assertEqual(0, empty['totalKcal'])


if __name__ == '__main__':
    started = time.monotonic()
    result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(DiaryIntegrationTest))
    Path('results').mkdir(exist_ok=True)
    report = {'timestamp': datetime.now(timezone.utc).isoformat(), 'tests_run': result.testsRun,
              'failures': len(result.failures), 'errors': len(result.errors),
              'duration_seconds': round(time.monotonic() - started, 2), 'success': result.wasSuccessful()}
    Path('results/latest.json').write_text(json.dumps(report, indent=2) + '\n')
    raise SystemExit(0 if result.wasSuccessful() else 1)
