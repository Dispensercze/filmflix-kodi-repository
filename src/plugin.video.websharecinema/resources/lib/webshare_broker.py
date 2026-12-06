# -*- coding: utf-8 -*-
import json
import urllib.request
import urllib.error

BROKER_URL = 'https://hqnetgsadbtljrzkchnk.supabase.co/functions/v1/webshare-broker'

class WebshareError(Exception):
    pass

class WebshareBroker:
    def __init__(self, pin, force_https=True):
        self.pin = pin
        self.force_https = force_https

    def _request(self, payload):
        data = dict(payload)
        data['pin'] = self.pin
        req = urllib.request.Request(
            BROKER_URL,
            data=json.dumps(data).encode('utf-8'),
            headers={'Content-Type': 'application/json', 'Accept': 'application/json'},
            method='POST'
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as response:
                raw = response.read().decode('utf-8')
        except urllib.error.HTTPError as exc:
            try:
                detail = json.loads(exc.read().decode('utf-8')).get('error', str(exc))
            except Exception:
                detail = str(exc)
            raise WebshareError(detail)
        except Exception as exc:
            raise WebshareError('Spojení s Filmflix serverem selhalo: %s' % exc)
        try:
            result = json.loads(raw)
        except Exception:
            raise WebshareError('Filmflix server vrátil neplatnou odpověď.')
        if result.get('error'):
            raise WebshareError(result['error'])
        return result

    def search(self, query, offset=0, limit=30, sort='recent'):
        result = self._request({'action': 'search', 'query': query,
            'offset': int(offset), 'limit': int(limit)})
        return result.get('results', [])

    def file_link(self, ident):
        result = self._request({'action': 'file_link', 'ident': ident,
            'force_https': bool(self.force_https)})
        return result.get('link', '')
