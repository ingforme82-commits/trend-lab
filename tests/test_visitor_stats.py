import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
import unittest
import urllib.request
import urllib.error
from http.server import ThreadingHTTPServer

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import visitor_stats as stats
import rt_serve

NOW = 1794838400


class VisitorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / 'visitors.sqlite3'

    def tearDown(self):
        self.tmp.cleanup()

    def beat(self, browser='a', page='b', at=NOW):
        stats.heartbeat(self.db, {'browser': browser * 32, 'page': page * 32}, at)

    def test_missing_and_corrupt_are_not_zero(self):
        self.assertIsNone(stats.summary(self.db)['online'])
        self.db.write_text('bad database')
        self.assertFalse(stats.summary(self.db)['available'])

    def test_heartbeats_do_not_inflate_visits_or_views(self):
        self.beat()
        self.beat(at=NOW + 30)
        row = stats.summary(self.db, NOW + 40)
        self.assertEqual(row['online'], 1)
        self.assertEqual(row['today'], {'day': '2026-11-16', 'browsers': 1, 'pageviews': 1})

    def test_tabs_deduplicate_browsers_and_timeout(self):
        self.beat()
        self.beat(page='c', at=NOW + 10)
        self.beat(browser='d', page='e', at=NOW + 10)
        row = stats.summary(self.db, NOW + 20)
        self.assertEqual(row['online'], 2)
        self.assertEqual(row['today']['pageviews'], 3)
        self.assertEqual(stats.summary(self.db, NOW + 131)['online'], 0)

    def test_kst_day_boundary_and_cumulative_semantics(self):
        self.beat(at=1794831599)  # before next test day, use explicit UTC conversion below
        from datetime import datetime
        t = datetime.fromisoformat('2026-11-16T23:59:59+09:00').timestamp()
        self.beat(at=t)
        self.beat(at=t + 2)
        row = stats.summary(self.db, t + 2)
        self.assertEqual(row['today']['day'], '2026-11-17')
        self.assertEqual(row['total_visits'], 2)
        self.assertFalse(row['unique_people_verified'])

    def test_extra_personal_fields_rejected(self):
        with self.assertRaises(ValueError):
            stats.heartbeat(self.db, {'browser': 'a' * 32, 'page': 'b' * 32, 'email': 'private@example.com'}, NOW)
        self.beat()
        data = json.dumps(stats.summary(self.db, NOW))
        self.assertNotIn('a' * 32, data)
        self.assertNotIn('private', data)

    def beat2(self, browser='a', session='d', src='direct', human=1, at=NOW, page=None):
        stats.heartbeat(self.db, {'browser': browser * 32, 'page': (page or session) * 32, 'session': session * 32,
                                  'src': src, 'human': human}, at)

    def test_v2_payload_validation(self):
        ok = {'browser': 'a' * 32, 'page': 'b' * 32, 'session': 'c' * 32, 'src': 'blog', 'human': 1}
        self.assertTrue(stats.valid(ok))
        self.assertFalse(stats.valid({**ok, 'src': 'https://evil.example/?q=x'}))
        self.assertFalse(stats.valid({**ok, 'human': True}))
        self.assertFalse(stats.valid({**ok, 'extra': 1}))

    def test_windows_channels_humans_and_returns(self):
        day = 86400
        self.beat2('a', 'd', 'blog')                       # 1일: a 블로그로 들어와 클릭
        self.beat2('a', 'd', 'blog', at=NOW + 30)          # 같은 창 신호 — 방문 1회
        self.beat2('b', 'e', 'direct', human=0)            # b 는 클릭·스크롤 없음 → 사람 아님
        self.beat2('a', 'f', 'naver', at=NOW + 2 * day)    # 3일: a 다시 옴(재방문), 새 창
        self.beat2('c', '0', 'kakao', at=NOW + 2 * day)    # 3일: c 처음
        self.beat2('c', '0', 'kakao', human=0, at=NOW + 2 * day + 30)   # 사람 표시는 꺼지지 않음
        r = stats.channels(self.db, 14, NOW + 2 * day + 60)
        d1, d3 = r['days']
        self.assertEqual((d1['windows'], d1['human_windows'], d1['new'], d1['returning']), (2, 1, 1, 0))
        self.assertEqual(d1['sources'], {'blog': 1})
        self.assertEqual((d3['windows'], d3['human_windows'], d3['new'], d3['returning']), (2, 2, 1, 1))
        self.assertEqual(d3['sources'], {'naver': 1, 'kakao': 1})
        self.assertEqual(r['return_rate_30d'], {'new_browsers': 2, 'came_back': 1})

    def test_v2_body_accepted_by_route(self):
        previous = rt_serve.VISITORS
        rt_serve.VISITORS = self.db
        server = ThreadingHTTPServer(('127.0.0.1', 0), rt_serve.H)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            body = json.dumps({'browser': 'a' * 32, 'page': 'b' * 32, 'session': 'c' * 32, 'src': 'google', 'human': 1}).encode()
            req = urllib.request.Request(f'http://127.0.0.1:{server.server_port}/presence', data=body,
                                         headers={'Origin': 'https://trlab.net', 'Content-Type': 'text/plain'})
            with urllib.request.urlopen(req) as response:
                self.assertEqual(response.status, 204)
        finally:
            server.shutdown()
            server.server_close()
            worker.join()
            rt_serve.VISITORS = previous
        self.assertEqual(stats.channels(self.db, 1, NOW)['days'][0]['sources'], {'google': 1})

    def test_public_route_only_accepts_origin_and_shape(self):
        previous = rt_serve.VISITORS
        rt_serve.VISITORS = self.db
        server = ThreadingHTTPServer(('127.0.0.1', 0), rt_serve.H)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        url = f'http://127.0.0.1:{server.server_port}'
        try:
            for origin, expected in [('https://other.example', 403), ('https://trlab.net.evil.example', 403), (stats.ORIGIN, 204), ('https://trlab.net', 204), ('https://www.trlab.net', 204)]:
                request = urllib.request.Request(url + '/presence', data=json.dumps({'browser':'a'*32,'page':'b'*32}).encode(), headers={'Origin':origin, 'Content-Type':'text/plain'})
                try:
                    with urllib.request.urlopen(request) as response:
                        self.assertEqual(response.status, expected)
                except urllib.error.HTTPError as error:
                    self.assertEqual(error.code, expected)
            for path in ['/presence', '/visitors.sqlite3', '/api/ops', '/stats']:
                with self.assertRaises(urllib.error.HTTPError) as caught:
                    urllib.request.urlopen(url + path)
                self.assertEqual(caught.exception.code, 404)
        finally:
            server.shutdown()
            server.server_close()
            worker.join()
            rt_serve.VISITORS = previous


if __name__ == '__main__':
    unittest.main()
