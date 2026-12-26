# -*- coding: utf-8 -*-
import json
import urllib.request
import urllib.error
import time
import urllib.parse
import xml.etree.ElementTree as ET
import uuid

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

    def device_uuid(self):
        # Derive a stable RFC 4122 UUID from this Kodi installation's private device key.
        return str(uuid.UUID(hex=self.device_key[:32]))

    def file_link(self, ident):
        # Webshare binds generated stream URLs to the public IP that requests
        # /api/file_link/. Generate the URL on Kodi itself, not on Supabase,
        # so the following media GET comes from the same public IP.
        result = self._request({'action': 'client_token'})
        token = result.get('token', '')
        if not token:
            raise WebshareError('Filmflix server neposkytl Webshare relaci zařízení.')

        webshare_uuid = self.device_uuid()
        form = urllib.parse.urlencode({
            'ident': ident,
            'wst': token,
            'download_type': 'video_stream',
            'device_uuid': webshare_uuid,
            'device_vendor': 'Filmflix',
            'device_model': 'Kodi',
            'force_https': '1' if self.force_https else '0'
        }).encode('utf-8')
        req = urllib.request.Request(
            'https://webshare.cz/api/file_link/',
            data=form,
            headers={
                'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
                'Accept': 'text/xml; charset=UTF-8',
                'Accept-Encoding': 'identity',
                'Referer': 'https://webshare.cz/',
                'User-Agent': 'Webshare-Cinema-Filmflix/2.0.7',
                'X-UUID': webshare_uuid
            },
            method='POST'
        )
        raw = ''
        for attempt in range(3):
            try:
                with urllib.request.urlopen(req, timeout=60) as response:
                    raw = response.read().decode('utf-8', 'replace')
                break
            except urllib.error.HTTPError as exc:
                if exc.code in (502, 503, 504) and attempt < 2:
                    time.sleep(1.5 * (attempt + 1))
                    continue
                raise WebshareError('Webshare API vrátilo HTTP %s.' % exc.code, exc.code)
            except (TimeoutError, urllib.error.URLError) as exc:
                if attempt < 2:
                    time.sleep(1.5 * (attempt + 1))
                    continue
                raise WebshareError('Přímé spojení s Webshare selhalo: %s' % exc)

        try:
            root = ET.fromstring(raw)
        except Exception:
            raise WebshareError('Webshare vrátilo neplatnou XML odpověď.')
        status = (root.findtext('status') or '').strip()
        if status != 'OK':
            message = (root.findtext('message') or root.findtext('code') or '').strip()
            raise WebshareError(message or 'Webshare odmítlo vytvořit streamovací odkaz.')
        link = (root.findtext('link') or '').strip()
        if not link.startswith('https://'):
            raise WebshareError('Webshare nevrátilo platný HTTPS streamovací odkaz.')
        return link
