# -*- coding: utf-8 -*-
import hashlib
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from .md5crypt import md5crypt

API = 'https://webshare.cz/api/'

class WebshareError(Exception):
    pass

class Webshare:
    def __init__(self, username, password, keep=True, force_https=True):
        self.username = username
        self.password = password
        self.keep = keep
        self.force_https = force_https
        self.token = ''

    def _post(self, method, params=None, authenticated=True):
        data = dict(params or {})
        if authenticated:
            if not self.token: raise WebshareError('Chybí přihlášení k Webshare.')
            data['wst'] = self.token
        req = urllib.request.Request(API + method + '/',
            data=urllib.parse.urlencode(data).encode('utf-8'),
            headers={'Content-Type': 'application/x-www-form-urlencoded; charset=UTF-8',
                     'Accept': 'text/xml; charset=UTF-8',
                     'Accept-Encoding': 'identity',
                     'Referer': 'https://webshare.cz/',
                     'User-Agent': 'Webshare-Cinema-Filmflix/2.1.7'})
        try:
            with urllib.request.urlopen(req, timeout=30) as response: raw = response.read()
        except Exception as exc:
            raise WebshareError('Síťová chyba Webshare: %s' % exc)
        try: root = ET.fromstring(raw)
        except Exception: raise WebshareError('Webshare vrátilo neplatnou XML odpověď.')
        if root.findtext('status', '') != 'OK':
            message = root.findtext('message') or root.findtext('code') or 'Neznámá chyba API'
            raise WebshareError(message)
        return root

    def login(self):
        salt_root = self._post('salt', {'username_or_email': self.username}, False)
        salt = salt_root.findtext('salt')
        if not salt: raise WebshareError('Webshare neposkytlo přihlašovací salt.')
        password_hash = hashlib.sha1(md5crypt(self.password, salt).encode('utf-8')).hexdigest()
        # Keep the additional digest used by established Webshare Kodi clients.
        login_digest = hashlib.md5(
            (self.username + ':Webshare:' + self.password).encode('utf-8')
        ).hexdigest()
        root = self._post('login', {
            'username_or_email': self.username,
            'password': password_hash,
            'digest': login_digest,
            'keep_logged_in': 1 if self.keep else 0
        }, False)
        self.token = root.findtext('token') or ''
        if not self.token: raise WebshareError('Přihlášení nevrátilo session token.')
        return True

    def user_data(self):
        """Return the authenticated Webshare profile for local session verification."""
        return self._post('user_data', {'skip_vip_check': 0})

    def search(self, query, offset=0, limit=30, sort='recent'):
        root = self._post('search', {'what': query, 'sort': sort, 'limit': int(limit),
            'offset': int(offset), 'category': 'video'})
        result = []
        for node in root.findall('file'):
            result.append({'ident': node.findtext('ident', ''), 'name': node.findtext('name', 'Neznámý soubor'),
                'type': node.findtext('type', ''), 'size': node.findtext('size', '0'),
                'password': node.findtext('password', '0'), 'img': node.findtext('img', '')})
        return result

    def file_link(self, ident):
        root = self._post('file_link', {'ident': ident, 'download_type': 'file_download',
            'force_https': 1 if self.force_https else 0})
        return root.findtext('link', '')
