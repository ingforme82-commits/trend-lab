"""실시간 값(rt.json)을 사이트로 바로 내보내는 작은 웹 서버 + Cloudflare 무료 터널. 2026-11-16 운영자 승인(③).

GitHub 를 거치면 몇 분 늦는다 → Oracle 서버 → (Cloudflare 터널 https) → 사이트가 2초마다 직접 받는다.
- 공개 시세 GET /rt, 게시 검증을 통과한 공개 뉴스·채널·5일선 GET /news, 익명 집계 POST /presence만 받는다. 키·계좌·주문 정보는 내보내지 않는다.
- 12/5 방문 집계에 새 창(세션)·유입 채널·사람 표시·재방문 추가(visitor_stats.py, 본문 512바이트까지).
- 12/5 화면 문구 번역 중계 GET·POST /tr(ui_translate.py, 상태는 GET /tr?lang=_stats · 12/5 한도 조정). ui_translate.py 만 바꾸면 autopull 이 재시작하지 않으니 이 파일도 함께 고친다.
- 12/5 ⭐ 내 종목 일봉 조회 GET /q?code=TSLA(daily_q.py — 사이트 주소에서 온 요청만, 10분 저장·접속당 한도). daily_q.py 만 바꾸면 재시작이 안 되니 이 파일도 함께 고친다.
- 12/15 아시아 지수 실시간 GET /asia(asia_rt — 대만 가권·니케이·상하이·CSI300·항셍, 15초 저장, 사이트 주소에서 온 요청만).
- 12/7 넥장 프리·애프터 현재가 GET /nx?codes=005930,000660(daily_q.nx — 사이트 주소에서 온 요청만, 50초 저장).
- 12/5 ⭐ 담기 익명 집계 POST /pick {code}(pick_stats.py — 날짜·종목코드·횟수만, 운영자 전용 확인 python3 tools/pick_stats.py).
- 터널 주소(https://….trycloudflare.com)는 rt_url.txt 에 적고, live_news 가 news.json 'rt_url' 로 싣는다(주소가 바뀌어도 사이트가 따라감).
- 비용 0: Cloudflare 무료 빠른 터널(계정·도메인 불필요). 고정 주소가 필요하면 도메인(연 1~2만 원) — 운영자 확인 뒤.

  python3 tools/rt_serve.py            # 웹 서버(127.0.0.1:8787) + 터널(cloudflared 있으면)
  python3 tools/rt_serve.py --no-tunnel
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import keystore  # noqa: E402
import visitor_stats  # noqa: E402
import fast_feed  # noqa: E402
import ui_translate  # noqa: E402
import daily_q  # noqa: E402
import extended  # noqa: E402
import us_session  # noqa: E402
import pick_stats  # noqa: E402
import asia_rt  # noqa: E402
import nx_live  # noqa: E402

RT = keystore.state_dir() / "rt.json"
URL_FILE = keystore.state_dir() / "rt_url.txt"
PORT = 8787
VISITORS = keystore.state_dir() / 'visitors.sqlite3'

USQ_TTL = 25
USQ_MAX = 4
_usq_lock = threading.Lock()
_usq_cache: dict[str, tuple[float, dict | None]] = {}


def us_quotes(codes_raw: str) -> dict:
    """종목 검색용 미국 현재가. 최대 4종목, 25초 서버 캐시로 외부 시세 호출을 제한한다."""
    codes = []
    for raw in str(codes_raw or "").split(","):
        c = daily_q.valid(raw)
        if c and daily_q.US.match(c) and c not in codes:
            codes.append(c)
        if len(codes) >= USQ_MAX:
            break
    now = time.time()
    out: dict[str, dict] = {}
    for code in codes:
        with _usq_lock:
            hit = _usq_cache.get(code)
        if hit and now - hit[0] < USQ_TTL:
            q = hit[1]
        else:
            try:
                q = extended.market_quote(code)
            except Exception:
                q = None
            with _usq_lock:
                _usq_cache[code] = (now, q)
                if len(_usq_cache) > 500:
                    for old, _ in sorted(_usq_cache.items(), key=lambda x: x[1][0])[:100]:
                        _usq_cache.pop(old, None)
        if q:
            out[code] = q
    return {"us": us_session.now_state(now), "q": out}



class H(BaseHTTPRequestHandler):
    def _tr_headers(self, origin: str | None, cache: str = 'no-store') -> None:
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Access-Control-Allow-Origin', origin or '*')
        self.send_header('Vary', 'Origin')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Cache-Control', cache)

    def _tr_post(self):
        """12/5 화면 문구 번역 중계(ui_translate.py). 사이트 주소에서 온 요청만, 본문 32KB 이하."""
        origin = self.headers.get('Origin')
        if origin not in visitor_stats.ORIGINS:
            self.send_error(403)
            return
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 32768:
                self.send_error(413)
                return
            self.connection.settimeout(5)
            payload = json.loads(self.rfile.read(size))
            ip = self.headers.get('CF-Connecting-IP') or self.client_address[0]
            out = ui_translate.translate(str(payload.get('lang')), payload.get('q'), ip)
        except (ValueError, UnicodeError, AttributeError):
            self.send_error(400)
            return
        except Exception:
            self.send_error(503)
            return
        body = json.dumps({'t': out}, ensure_ascii=False).encode('utf-8')
        self.send_response(200)
        self._tr_headers(origin)
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):  # noqa: N802
        if self.path == '/tr':
            self._tr_post()
            return
        if self.path == '/pick':
            origin = self.headers.get('Origin')
            if origin not in visitor_stats.ORIGINS:
                self.send_error(403)
                return
            try:
                size = int(self.headers.get('Content-Length', '0'))
                if not 0 < size <= 128:
                    self.send_error(413)
                    return
                self.connection.settimeout(5)
                payload = json.loads(self.rfile.read(size))
                pick_stats.add(payload, self.headers.get('CF-Connecting-IP') or self.client_address[0])
            except (ValueError, UnicodeError):
                self.send_error(400)
                return
            except Exception:
                self.send_error(503)
                return
            self.send_response(204)
            self.send_header('Access-Control-Allow-Origin', origin)
            self.send_header('Vary', 'Origin')
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            return
        if self.path != '/presence':
            self.send_error(404)
            return
        origin = self.headers.get('Origin')
        if origin not in visitor_stats.ORIGINS:
            self.send_error(403)
            return
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= 512:
                self.send_error(413)
                return
            self.connection.settimeout(5)
            payload = json.loads(self.rfile.read(size))
            if not visitor_stats.valid(payload):
                self.send_error(400)
                return
            visitor_stats.heartbeat(VISITORS, payload)
        except (ValueError, UnicodeError):
            self.send_error(400)
            return
        except Exception:
            self.send_error(503)
            return
        self.send_response(204)
        self.send_header('Access-Control-Allow-Origin', origin)
        self.send_header('Vary', 'Origin')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()

    def do_GET(self):  # noqa: N802
        if self.path.split('?')[0] == '/tr':
            lang = parse_qs(urlsplit(self.path).query).get('lang', [''])[0]
            body = json.dumps(ui_translate.table(lang), ensure_ascii=False).encode('utf-8')
            self.send_response(200)
            self._tr_headers(None, 'public, max-age=120')
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path.split('?')[0] == '/asia':               # 12/15 대만·일본·중국·홍콩 지수 실시간(15초 저장)
            origin = self.headers.get('Origin')
            if origin not in visitor_stats.ORIGINS:
                self.send_error(403)
                return
            try:
                out = asia_rt.snapshot()
            except Exception:
                out = {'rows': []}
            body = json.dumps(out, ensure_ascii=False).encode('utf-8')
            self.send_response(200)
            self._tr_headers(origin, 'public, max-age=10')
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path.split('?')[0] == '/nx':                 # 12/17: 005935 NXT 전용 REST 보완도 daily_q.nx에서 처리
            origin = self.headers.get('Origin')
            if origin not in visitor_stats.ORIGINS:
                self.send_error(403)
                return
            codes = parse_qs(urlsplit(self.path).query).get('codes', [''])[0]
            ip = self.headers.get('CF-Connecting-IP') or self.client_address[0]
            try:
                out = daily_q.nx(codes, ip)
            except Exception:
                out = {'session': None, 'q': {}}
            body = json.dumps(out, ensure_ascii=False).encode('utf-8')
            self.send_response(200)
            self._tr_headers(origin, 'private, max-age=30')
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path.split('?')[0] == '/usq':                # 12/7 미국 23/5: 내 종목·검색 현재 세션 가격
            origin = self.headers.get('Origin')
            if origin not in visitor_stats.ORIGINS:
                self.send_error(403)
                return
            codes = parse_qs(urlsplit(self.path).query).get('codes', [''])[0]
            try:
                out = us_quotes(codes)
            except Exception:
                out = {'us': us_session.now_state(), 'q': {}}
            body = json.dumps(out, ensure_ascii=False).encode('utf-8')
            self.send_response(200)
            self._tr_headers(origin, 'private, max-age=20')
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path.split('?')[0] == '/q':
            origin = self.headers.get('Origin')
            if origin not in visitor_stats.ORIGINS:
                self.send_error(403)
                return
            code = parse_qs(urlsplit(self.path).query).get('code', [''])[0]
            ip = self.headers.get('CF-Connecting-IP') or self.client_address[0]
            try:
                out = daily_q.get(code, ip)
            except Exception:
                out = {'code': code[:12], 'rows': []}
            body = json.dumps(out, ensure_ascii=False).encode('utf-8')
            self.send_response(200)
            self._tr_headers(origin, 'private, max-age=300')
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path.split('?')[0] == '/news':
            try:
                body, etag = fast_feed.read_public()
            except Exception:
                self.send_response(503)
                self.send_header('Access-Control-Allow-Origin', '*')
                self.send_header('Cache-Control', 'no-store')
                self.end_headers()
                return
            not_modified = self.headers.get('If-None-Match') == etag
            query_match = parse_qs(urlsplit(self.path).query).get('tag', [''])[0] == etag
            self.send_response(204 if query_match else 304 if not_modified else 200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.send_header('Access-Control-Expose-Headers', 'ETag')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('ETag', etag)
            self.end_headers()
            if not not_modified and not query_match:
                self.wfile.write(body)
            return
        if self.path.split("?")[0] != "/rt":
            self.send_response(404)
            self.end_headers()
            return
        try:
            body = RT.read_bytes()
        except OSError:
            body = b'{"q":{}}'
        nx = nx_live.read()                                  # 12/30: 넥장 프리·애프터 전 종목(약 2초마다)
        if nx:
            try:
                body = json.dumps({**json.loads(body), "nx": nx}, ensure_ascii=False).encode("utf-8")
            except ValueError:
                pass
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):  # 접속 기록은 남기지 않는다
        pass


def tunnel() -> None:
    """cloudflared 빠른 터널을 띄우고 주소를 rt_url.txt 에 적는다. 끊기면 다시."""
    while True:
        try:
            p = subprocess.Popen(["cloudflared", "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{PORT}"],
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        except FileNotFoundError:
            print("cloudflared 없음 → 터널 없이 웹 서버만(설치: scripts/oracle_rt_setup.sh)", flush=True)
            return
        for line in p.stdout:
            m = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", line)
            if m:
                URL_FILE.write_text(m.group(0), encoding="utf-8")
                print("터널 주소:", m.group(0), flush=True)
        p.wait()
        URL_FILE.unlink(missing_ok=True)
        time.sleep(10)


def url() -> str | None:
    """live_news 용: 지금 터널 주소(10분 넘게 rt.json 이 안 바뀌면 None — 죽은 값은 내보내지 않음)."""
    try:
        if time.time() - RT.stat().st_mtime > 600:
            return None
        u = URL_FILE.read_text(encoding="utf-8").strip()
        return u if u.startswith("https://") else None
    except OSError:
        return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-tunnel", action="store_true")
    a = ap.parse_args()
    if not a.no_tunnel:
        threading.Thread(target=tunnel, daemon=True).start()
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()


if __name__ == "__main__":
    main()

# 12/17 20시: 삼성전자우 검증 WS / 국내 확장세션 보완 로더 갱신.
