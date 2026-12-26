# -*- coding: utf-8 -*-
import json
import urllib.request
import urllib.error
import urllib.parse
import time
import xml.etree.ElementTree as ET

BROKER_URL = 'https://hqnetgsadbtljrzkchnk.supabase.co/functions/v1/webshare-broker'


class WebshareError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def validate_stream_link(value):
    """Validate an HTTPS link and prefer the VIP host for Webshare media URLs."""
    if not isinstance(value, str):
        raise WebshareError('Filmflix server nevrátil streamovací odkaz.')
    link = value.strip()
    if not link:
        raise WebshareError('Filmflix server nevrátil streamovací odkaz.')
    try:
        parsed = urllib.parse.urlsplit(link)
        hostname = parsed.hostname
    except (TypeError, ValueError):
        raise WebshareError('Filmflix server vrátil neplatný streamovací odkaz.')
    if parsed.scheme.lower() != 'https' or not hostname:
        raise WebshareError('Filmflix server vrátil neplatný HTTPS streamovací odkaz.')

    # Webshare can return a free.* host even for an account whose VIP link
    # works. Switch only the host label; preserve the signed path and query.
    lower_host = hostname.lower()
    host_port = parsed.netloc.rsplit('@', 1)[-1]
    if lower_host.startswith('free.') and lower_host.endswith('.wsfiles.cz') and host_port[:5].lower() == 'free.':
        user_info = parsed.netloc[:-len(host_port)]
        vip_host_port = 'vip.' + host_port[5:]
        link = parsed._replace(netloc=user_info + vip_host_port).geturl()
    return link


def kodi_stream_url(value):
    """Attach Webshare-friendly HTTP headers to a direct media URL for Kodi."""
    link = validate_stream_link(value)
    hostname = urllib.parse.urlsplit(link).hostname.lower()
    if not (hostname == 'wsfiles.cz' or hostname.endswith('.wsfiles.cz')
            or hostname == 'webshare.cz' or hostname.endswith('.webshare.cz')):
        return link

    # Kodi's default HTTP identity can be rejected while the same signed link
    # works in VLC. Use a standard browser User-Agent and the Webshare Referer.
    headers = {
        'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                       'AppleWebKit/537.36 (KHTML, like Gecko) '
                       'Chrome/120.0.0.0 Safari/537.36'),
        'Referer': 'https://webshare.cz/',
    }
    return link + '|' + urllib.parse.urlencode(headers)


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
                    error_data = json.loads(exc.read().decode('utf-8'))
                    if isinstance(error_data, dict):
                        detail = error_data.get('error', '')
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
        if not isinstance(result, dict):
            raise WebshareError('Filmflix server vrátil neočekávaný formát odpovědi.')
        if result.get('error'):
            raise WebshareError(result['error'])
        return result

    def ensure_connected(self, username='', password='', force_login=False):
        """Reuse the saved device token; authenticate only when no token exists."""
        status = self.status()
        if force_login or not status.get('connected'):
            if not username or not password:
                raise WebshareError(
                    'Webshare není připojené a chybí přihlašovací údaje.'
                )
            self.connect(username, password)
        return True

    def connect(self, username, password):
        return self._request({'action': 'connect', 'username': username, 'password': password})

    def status(self):
        return self._request({'action': 'status'})

    def search(self, query, offset=0, limit=30, sort='recent'):
        result = self._request({'action': 'search', 'query': query,
            'offset': int(offset), 'limit': int(limit)})
        return result.get('results', [])

    def client_token(self):
        """Get the Webshare session token for this registered Kodi device."""
        result = self._request({'action': 'client_token'})
        token = result.get('token')
        if not isinstance(token, str) or not token.strip():
            raise WebshareError('Filmflix server neposkytl relaci Webshare pro toto zařízení.')
        return token.strip()

    def file_link(self, ident):
        """Resolve a direct file link on the Kodi device, not on the Filmflix server.

        Webshare can bind a short-lived file_link URL to the IP that requested
        it. Calling file_link from Supabase and then playing it on the Kodi
        device can therefore produce an unusable URL. The broker only releases
        the stored session token to this registered device; the API request
        below is made directly from Kodi's network.
        """
        if not isinstance(ident, str) or not ident.strip():
            raise WebshareError('Chybí identifikátor souboru Webshare.')
        token = self.client_token()
        payload = urllib.parse.urlencode({
            'ident': ident.strip(),
            'wst': token,
            'download_type': 'file_download',
            'force_https': '1' if self.force_https else '0',
        }).encode('utf-8')
        req = urllib.request.Request(
            'https://webshare.cz/api/file_link/',
            data=payload,
            headers={
                'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
                'Accept': 'text/xml; charset=UTF-8',
                'Accept-Encoding': 'identity',
                'Referer': 'https://webshare.cz/',
                'User-Agent': 'Webshare-Cinema-Filmflix/2.1.5',
            },
            method='POST'
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            raise WebshareError('Webshare API vrátilo HTTP %s.' % exc.code, exc.code)
        except (TimeoutError, urllib.error.URLError) as exc:
            raise WebshareError('Přímé spojení s Webshare selhalo: %s' % exc)
        try:
            root = ET.fromstring(raw)
        except Exception:
            raise WebshareError('Webshare vrátilo neplatnou XML odpověď.')
        status = root.findtext('.//status') or ''
        if status.strip().upper() != 'OK':
            message = (root.findtext('.//message') or root.findtext('.//code') or '').strip()
            raise WebshareError(message or 'Webshare odmítlo vytvoření streamovacího odkazu.')
        return validate_stream_link(root.findtext('.//link'))
