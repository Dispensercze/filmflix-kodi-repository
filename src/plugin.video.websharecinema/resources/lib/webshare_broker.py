# -*- coding: utf-8 -*-
import json
import urllib.request
import urllib.error
import time

BROKER_URL = 'https://hqnetgsadbtljrzkchnk.supabase.co/functions/v1/webshare-broker'

class WebshareError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status

class WebshareBroker:
    def __init__(self, device_key, force_https=True):
        self.device_key = device_key
        self.force_https = force_https

    def _request(self, payload):
        data = dict(payload)
        req = urllib.request.Request(
            BROKER_URL,
            data=json.dumps(data).encode('utf-8'),
            headers={'Content-Type': 'application/json', 'Accept': 'application/json',
                     'x-filmflix-device': self.device_key},
            method='POST'
        )
        raw = ''
        for attempt in range(3):
            try:
                with urllib.request.urlopen(req, timeout=60) as response:
                    raw = response.read().decode('utf-8')
                break
            except urllib.error.HTTPError as exc:
                detail = ''
                try:
                    detail = json.loads(exc.read().decode('utf-8')).get('error', '')
                except Exception:
                    pass
                if exc.code in (502, 503, 504) and 'Webshare HTTP 403' not in detail and attempt < 2:
                    time.sleep(1.5 * (attempt + 1))
                    continue
                raise WebshareError(detail or str(exc), exc.code)
            except (TimeoutError, urllib.error.URLError) as exc:
                if attempt < 2:
                    time.sleep(1.5 * (attempt + 1))
                    continue
                raise WebshareError('Spojení s Filmflix serverem selhalo: %s' % exc)
        try:
            result = json.loads(raw)
        except Exception:
            raise WebshareError('Filmflix server vrátil neplatnou odpověď.')
        if result.get('error'):
            raise WebshareError(result['error'])
        return result

    def connect(self, username, password):
        return self._request({'action': 'connect', 'username': username, 'password': password})

    def status(self):
        return self._request({'action': 'status'})

    def search(self, query, offset=0, limit=30, sort='recent'):
        result = self._request({'action': 'search', 'query': query,
            'offset': int(offset), 'limit': int(limit)})
        return result.get('results', [])

    def file_link(self, ident):
        # Resolve through the signed Filmflix proxy. The server generates the
        # Webshare link and fetches the media with the same UUID and headers,
        # preserving them across Webshare redirects.
        result = self._request({'action': 'file_link', 'ident': ident})
        link = result.get('link', '')
        if not link.startswith('https://'):
            raise WebshareError('Filmflix server nevrátil platný streamovací odkaz.')
        return link
