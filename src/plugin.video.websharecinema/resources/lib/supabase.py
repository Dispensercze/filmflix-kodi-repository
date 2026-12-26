# -*- coding: utf-8 -*-
import json
import urllib.parse
import urllib.request

SUPABASE_URL = 'https://hqnetgsadbtljrzkchnk.supabase.co'
SUPABASE_KEY = 'sb_publishable_sMzU2bj_tsBE-a-11dDdeg_2Rc-KMvB'
SUPABASE_ANON_JWT = 'eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImhxbmV0Z3NhZGJ0bGpyemtjaG5rIiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTY1NTE3MzUsImV4cCI6MjExMjEyNzczNX0.fNuPpegojoyl8GeRd1kWkxyQDQY6JaHDRIw4aQvjDvU'

class SupabaseError(Exception):
    pass

class Supabase:
    def __init__(self, email='', password=''):
        self.email = email
        self.password = password
        self.access_token = ''
        self.user_id = ''

    def _request(self, path, method='GET', payload=None, authenticated=True, extra_headers=None):
        url = SUPABASE_URL + path
        headers = {'apikey': SUPABASE_KEY, 'Content-Type': 'application/json', 'Accept': 'application/json'}
        if authenticated and self.access_token: headers['Authorization'] = 'Bearer ' + self.access_token
        elif authenticated: headers['Authorization'] = 'Bearer ' + SUPABASE_ANON_JWT
        if extra_headers: headers.update(extra_headers)
        data = None if payload is None else json.dumps(payload).encode('utf-8')
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=30) as response: raw = response.read().decode('utf-8')
        except Exception as exc:
            detail = ''
            try: detail = exc.read().decode('utf-8')
            except Exception: pass
            raise SupabaseError(detail or str(exc))
        if not raw: return {}
        try: return json.loads(raw)
        except Exception: return raw

    def sign_in(self):
        if not self.email or not self.password: raise SupabaseError('Vyplň e-mail a heslo ke cloudovému účtu v nastavení.')
        data = self._request('/auth/v1/token?grant_type=password', 'POST', {'email': self.email, 'password': self.password}, authenticated=False)
        self.access_token = data.get('access_token', '')
        self.user_id = (data.get('user') or {}).get('id', '')
        if not self.access_token or not self.user_id: raise SupabaseError('Cloudové přihlášení nevrátilo platnou relaci.')
        return True

    def sign_up(self):
        return self._request('/auth/v1/signup', 'POST', {'email': self.email, 'password': self.password}, authenticated=False)

    def catalog(self, media_type=None, limit=80, audio_filter=None, sort='added'):
        requested = max(1, min(5000, int(limit)))
        page_size = 1000
        rows = []
        while len(rows) < requested:
            current = min(page_size, requested - len(rows))
            offset = len(rows)
            order = ('created_at.desc.nullslast,tmdb_id.desc'
                     if sort == 'added' else 'release_date.desc.nullslast,tmdb_id.desc')
            query = ('?select=*&or=(webshare_available.eq.true,is_manual.eq.true)'
                     '&order=%s&limit=%d&offset=%d') % (urllib.parse.quote(order, safe=',.'), current, offset)
            if media_type in ('movie', 'tv'):
                query += '&media_type=eq.' + media_type
            if audio_filter in ('cz', 'en'):
                query += '&webshare_languages=cs.%7B' + audio_filter + '%7D'
            page = self._request('/rest/v1/catalog_titles' + query)
            if not isinstance(page, list):
                raise SupabaseError('Katalog vrátil neočekávanou odpověď.')
            rows.extend(page)
            if len(page) < current:
                break
        return rows[:requested]

    def catalog_title(self, tmdb_id, media_type='tv'):
        """Fetch one exact catalogue row, including manually curated metadata."""
        try:
            numeric_id = int(tmdb_id)
        except (TypeError, ValueError):
            raise SupabaseError('Neplatné TMDB ID seriálu.')
        media_type = str(media_type or 'tv').strip().lower()
        if media_type not in ('movie', 'tv'):
            raise SupabaseError('Neplatný typ katalogového záznamu.')
        query = ('?select=*&tmdb_id=eq.%d&media_type=eq.%s&limit=1' %
                 (numeric_id, urllib.parse.quote(media_type, safe='')))
        rows = self._request('/rest/v1/catalog_titles' + query)
        if not isinstance(rows, list):
            raise SupabaseError('Katalog vrátil neočekávanou odpověď.')
        return rows[0] if rows else None

    def sync_tmdb(self, query, media_type):
        return self._request('/functions/v1/catalog-sync', 'POST', {'action': 'search', 'query': query, 'media_type': media_type})

    def episode_metadata(self, tmdb_id, season):
        return self._request('/functions/v1/catalog-sync', 'POST', {
            'action': 'episode_metadata', 'tmdb_id': int(tmdb_id), 'season': int(season)
        }, authenticated=False)

    def sync_catalog(self, pages=2):
        return self._request('/functions/v1/catalog-sync', 'POST', {'action': 'sync', 'pages': int(pages)})

    def favorites(self):
        return self._request('/rest/v1/user_favorites?select=*&order=created_at.desc')

    def add_favorite(self, tmdb_id, media_type):
        return self._request('/rest/v1/user_favorites', 'POST', {'user_id': self.user_id, 'tmdb_id': int(tmdb_id), 'media_type': media_type},
            extra_headers={'Prefer': 'resolution=ignore-duplicates,return=minimal'})

    def remove_favorite(self, tmdb_id, media_type):
        path = '/rest/v1/user_favorites?tmdb_id=eq.%s&media_type=eq.%s&user_id=eq.%s' % (int(tmdb_id), urllib.parse.quote(media_type), self.user_id)
        return self._request(path, 'DELETE', extra_headers={'Prefer': 'return=minimal'})

    def add_history(self, tmdb_id, media_type):
        return self._request('/rest/v1/watch_history', 'POST', {'user_id': self.user_id, 'tmdb_id': int(tmdb_id), 'media_type': media_type},
            extra_headers={'Prefer': 'return=minimal'})

    def history(self):
        return self._request('/rest/v1/watch_history?select=*&order=watched_at.desc&limit=100')

    def progress_rows(self):
        return self._request('/rest/v1/watch_progress?select=*&user_id=eq.%s&completed=eq.false&position_seconds=gt.30&order=updated_at.desc&limit=100' % self.user_id)

    def get_progress(self, tmdb_id, media_type, season=None, episode=None):
        query = '/rest/v1/watch_progress?select=*&user_id=eq.%s&tmdb_id=eq.%s&media_type=eq.%s' % (
            self.user_id, int(tmdb_id), urllib.parse.quote(media_type))
        query += '&season_number=' + ('is.null' if season is None else 'eq.%s' % int(season))
        query += '&episode_number=' + ('is.null' if episode is None else 'eq.%s' % int(episode))
        rows = self._request(query + '&limit=1')
        return rows[0] if rows else None

    def save_progress(self, tmdb_id, media_type, position, duration, season=None, episode=None, completed=False):
        existing = self.get_progress(tmdb_id, media_type, season, episode)
        payload = {
            'user_id': self.user_id, 'tmdb_id': int(tmdb_id), 'media_type': media_type,
            'season_number': int(season) if season is not None else None,
            'episode_number': int(episode) if episode is not None else None,
            'position_seconds': max(0, int(position)),
            'duration_seconds': max(0, int(duration)) if duration else None,
            'completed': bool(completed)
        }
        if existing:
            path = '/rest/v1/watch_progress?id=eq.%s&user_id=eq.%s' % (existing['id'], self.user_id)
            return self._request(path, 'PATCH', payload, extra_headers={'Prefer': 'return=minimal'})
        return self._request('/rest/v1/watch_progress', 'POST', payload,
            extra_headers={'Prefer': 'return=minimal'})
