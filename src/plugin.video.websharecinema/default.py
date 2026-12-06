# -*- coding: utf-8 -*-
import sys, os, json, urllib.parse, re, unicodedata, datetime
import xbmc, xbmcaddon, xbmcgui, xbmcplugin, xbmcvfs
from resources.lib.webshare import Webshare, WebshareError
from resources.lib.supabase import Supabase, SupabaseError

ADDON = xbmcaddon.Addon()
HANDLE = int(sys.argv[1])
BASE = sys.argv[0]

def notify(message, heading='Filmflix'):
    xbmcgui.Dialog().notification(heading, str(message), xbmcgui.NOTIFICATION_INFO, 5000)

def cloud(required=True):
    email = ADDON.getSetting('cloud_email').strip()
    password = ADDON.getSetting('cloud_password')
    if not email or not password:
        if required:
            xbmcgui.Dialog().ok('Filmflix', 'Pro oblíbené a historii nastav cloudový účet v Nastavení doplňku. Nejprve si můžeš účet vytvořit volbou Registrace cloudu.')
        return None
    api = Supabase(email, password)
    api.sign_in()
    return api

def webshare():
    username = ADDON.getSetting('webshare_username').strip()
    password = ADDON.getSetting('webshare_password')
    if not username or not password:
        xbmcgui.Dialog().ok('Filmflix', 'Nejprve zadej uživatelské jméno a heslo Webshare v Nastavení doplňku.')
        ADDON.openSettings()
        return None
    api = Webshare(username, password, force_https=ADDON.getSettingBool('force_https'))
    api.login()
    return api


def params():
    return dict(urllib.parse.parse_qsl(sys.argv[2][1:]))

def url_for(**kwargs):
    return BASE + '?' + urllib.parse.urlencode(kwargs)

def folder(label, mode, **kwargs):
    item = xbmcgui.ListItem(label=label)
    icon = ADDON.getAddonInfo('icon') or 'DefaultFolder.png'
    item.setArt({'icon': icon, 'thumb': icon, 'poster': icon})
    xbmcplugin.addDirectoryItem(HANDLE, url_for(mode=mode, **kwargs), item, True)

def human_size(value):
    try:
        size = float(value)
        for unit in ('B', 'KB', 'MB', 'GB', 'TB'):
            if size < 1024: return '%.1f %s' % (size, unit)
            size /= 1024
        return '%.1f PB' % size
    except Exception:
        return ''

def home():
    xbmcplugin.setContent(HANDLE, 'videos')
    folder('Filmy – všechny jazyky', 'catalog', kind='movie')
    folder('Filmy CZ – český dabing', 'catalog', kind='movie', audio='cz')
    folder('Filmy EN – anglický zvuk', 'catalog', kind='movie', audio='en')
    folder('Seriály', 'catalog', kind='tv')
    folder('Vyhledat soubor ve Webshare', 'ws_search')
    folder('Nastavení', 'settings')
    xbmcplugin.endOfDirectory(HANDLE)

def keyboard(heading, default=''):
    k = xbmc.Keyboard(default, heading)
    k.doModal()
    return k.getText().strip() if k.isConfirmed() else ''

def tmdb_search(kind=None):
    query = keyboard('Název filmu nebo seriálu')
    if not query: return xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
    media_type = kind or ('tv' if xbmcgui.Dialog().yesno('Typ obsahu', 'Hledáš seriál?') else 'movie')
    try:
        api = cloud(True)
        if not api: return xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
        result = api.sync_tmdb(query, media_type)
        if result.get('error'): raise SupabaseError(result['error'])
        notify('Do společné knihovny přidáno/aktualizováno: %s' % result.get('count', 0))
        show_catalog(media_type, query)
    except (SupabaseError, Exception) as exc:
        xbmcgui.Dialog().ok('Filmflix', 'Chyba katalogu: %s' % exc)
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)

def display_title(entry):
    # Prefer a readable Latin-script title when TMDB's localized title is
    # returned in a script that the active Kodi skin/font cannot render.
    title = (entry.get('title') or '').strip()
    original = (entry.get('original_title') or '').strip()
    def has_latin(value):
        return any('LATIN' in unicodedata.name(ch, '') for ch in value if ch.isalpha())
    if title and has_latin(title):
        return title
    if original and has_latin(original):
        return original
    return title or original or 'Bez názvu'

def show_catalog(media_type=None, search=None, audio_filter=None):
    try:
        items = Supabase().catalog(media_type, 100)
        # TMDB also returns announced/upcoming titles. Keep the public catalogue
        # limited to titles whose release/premiere date has arrived.
        today = datetime.date.today()
        released_items = []
        for entry in items:
            release_date = (entry.get('release_date') or '').strip()
            if release_date:
                try:
                    if datetime.date.fromisoformat(release_date[:10]) > today:
                        continue
                except ValueError:
                    # Do not hide an item solely because its date is malformed.
                    pass
            released_items.append(entry)
        items = released_items
        if search:
            needle = search.casefold()
            items = [x for x in items if needle in (x.get('title') or '').casefold()]
        items = filter_catalog_by_webshare(items, audio_filter)
        for movie in items:
            title = display_title(movie)
            year = (movie.get('release_date') or '')[:4]
            label = '%s (%s)' % (title, year) if year else title
            li = xbmcgui.ListItem(label=label)
            li.setInfo('video', {'title': title, 'plot': movie.get('overview') or '', 'year': int(year) if year.isdigit() else 0,
                'mediatype': 'movie' if movie.get('media_type') == 'movie' else 'tvshow',
                'genre': movie.get('genres') or [], 'rating': movie.get('vote_average') or 0})
            poster = movie.get('poster_path')
            art = 'https://image.tmdb.org/t/p/w500' + poster if poster else 'DefaultVideo.png'
            li.setArt({'thumb': art, 'poster': art, 'fanart': 'https://image.tmdb.org/t/p/w1280' + movie['backdrop_path'] if movie.get('backdrop_path') else art})
            li.setProperty('IsPlayable', 'false')
            xbmcplugin.addDirectoryItem(HANDLE, url_for(mode='availability', tmdb_id=movie['tmdb_id'], kind=movie['media_type'], title=title, original_title=movie.get('original_title') or '', year=year), li, True)
        xbmcplugin.endOfDirectory(HANDLE)
    except Exception as exc:
        xbmcgui.Dialog().ok('Filmflix', 'Katalog: %s' % exc)
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)

def normalize_filename(value):
    value = unicodedata.normalize('NFKD', str(value or ''))
    value = ''.join(ch for ch in value if not unicodedata.combining(ch))
    value = value.casefold()
    value = re.sub(r'\[[^\]]*\]|\([^\)]*\)', ' ', value)
    value = re.sub(r'[^a-z0-9]+', ' ', value)
    return ' '.join(value.split())

def title_match_score(filename, title, year=''):
    name = normalize_filename(filename)
    wanted = normalize_filename(title)
    if not name or not wanted:
        return 0
    ignored = {'the', 'a', 'an', 'and', 'of', 'to', 'in', 'on', 'at', 'for', 'film'}
    tokens = [t for t in wanted.split() if t not in ignored and len(t) > 1]
    if not tokens:
        tokens = wanted.split()
    matched = sum(1 for token in tokens if token in name.split())
    coverage = matched / max(1, len(tokens))
    # Do not accept loose substring matches such as "it" inside "titanic".
    if coverage < 0.75:
        return 0
    score = coverage * 100
    if wanted in name:
        score += 20
    if year:
        years = re.findall(r'(?<!\d)(?:19|20)\d{2}(?!\d)', name)
        if year in years:
            score += 25
        elif years and any(abs(int(y) - int(year)) > 1 for y in years):
            score -= 35
    # Prefer actual video files with useful quality labels, without requiring them.
    if re.search(r'\b(2160p|4k|1080p|720p|bluray|blu ray|web dl|webrip|hdtv)\b', name):
        score += 3
    return score


def filter_catalog_by_webshare(items, audio_filter=None):
    """Show titles available on Webshare and optionally matching an audio language.
    Language is inferred from filenames, not verified from media streams.
    """
    if not items:
        return items
    api = webshare()
    if not api:
        raise WebshareError('Přihlášení k Webshare je nutné pro ověření dostupnosti.')
    profile = xbmcvfs.translatePath(ADDON.getAddonInfo('profile'))
    xbmcvfs.mkdirs(profile)
    cache_path = os.path.join(profile, 'availability_cache.json')
    try:
        with open(cache_path, 'r', encoding='utf-8') as stream:
            cache = json.load(stream)
        if not isinstance(cache, dict):
            cache = {}
    except Exception:
        cache = {}
    now = datetime.datetime.now().timestamp()
    valid_for = 24 * 60 * 60
    visible = []
    progress = xbmcgui.DialogProgress()
    progress.create('Filmflix', 'Ověřuji dostupnost a jazyk ve Webshare…')
    try:
        total = len(items)
        for index, entry in enumerate(items):
            title = display_title(entry)
            year = (entry.get('release_date') or '')[:4]
            key = '%s:%s' % (entry.get('media_type', 'movie'), entry.get('tmdb_id', ''))
            cached = cache.get(key)
            cache_ok = (
                isinstance(cached, dict) and
                now - float(cached.get('checked_at', 0)) < valid_for and
                isinstance(cached.get('languages'), list)
            )
            if cache_ok:
                available = bool(cached.get('available'))
                languages = cached.get('languages', [])
            else:
                candidates = []
                for value in (title, entry.get('original_title') or ''):
                    value = (value or '').strip()
                    if value and value.casefold() not in [x.casefold() for x in candidates]:
                        candidates.append(value)
                matched_files = {}
                for candidate in candidates:
                    query = candidate + (' ' + year if year else '')
                    results = api.search(query, 0, 10, 'recent')
                    for result in results:
                        if title_match_score(result.get('name', ''), candidate, year) > 0:
                            matched_files[result.get('ident') or result.get('name')] = result
                available = bool(matched_files)
                languages = sorted(set(
                    lang
                    for result in matched_files.values()
                    for lang in audio_language_info(result.get('name', '')).get('languages', [])
                ))
                cache[key] = {
                    'available': available,
                    'languages': languages,
                    'checked_at': now
                }
            if available and (not audio_filter or audio_filter in languages):
                visible.append(entry)
            percent = int((index + 1) * 100 / total)
            progress.update(percent, 'Ověřuji: %s (%d/%d)' % (title, index + 1, total))
            if progress.iscanceled():
                raise WebshareError('Ověřování dostupnosti bylo přerušeno.')
        with open(cache_path, 'w', encoding='utf-8') as stream:
            json.dump(cache, stream, ensure_ascii=False)
    finally:
        progress.close()
    return visible



def file_language_info(filename):
    """Infer language tags from explicit filename markers; never claim certainty."""
    value = normalize_filename(filename)
    words = set(value.split())
    subtitles_cz = any(token in value for token in (
        'cz titulky', 'czech subtitles', 'cze subs', 'cz sub',
        'czsub', 'titulky cz', 'czech sub'
    ))
    subtitles_en = any(token in value for token in (
        'en titulky', 'english subtitles', 'eng subs', 'en sub', 'eng sub'
    ))
    subtitles_any = subtitles_cz or subtitles_en or bool(
        words.intersection({'sub', 'subs', 'subtitle', 'subtitles', 'titulky'})
    )
    audio_cz = (
        bool(words.intersection({'dabing', 'dubbing', 'dubbed'})) or
        any(token in value for token in ('cz audio', 'czech audio', 'cz dab', 'czech dub')) or
        (bool(words.intersection({'cz', 'cze', 'cesky', 'czech'})) and not subtitles_cz)
    )
    original = bool(words.intersection({'original', 'orig', 'originalni', 'originale'}))
    # "EN/ENG" is an explicit audio-language hint, but not proof of the movie's
    # original language; display it as English audio rather than "original".
    english_audio = bool(words.intersection({'englishaudio', 'engaudio'})) or 'english audio' in value
    multi_audio = bool(words.intersection({'dual', 'multi', 'multiaudio'}))
    labels = []
    if audio_cz:
        labels.append('CZ dabing')
    if subtitles_cz:
        labels.append('CZ titulky')
    elif subtitles_en:
        labels.append('EN titulky')
    elif subtitles_any:
        labels.append('Titulky (jazyk neuveden)')
    if original:
        labels.append('Originální zvuk')
    elif english_audio:
        labels.append('EN zvuk')
    if multi_audio:
        labels.append('Více zvukových stop')
    if not labels:
        labels.append('Jazyk neuveden')
    return {
        'labels': labels,
        'cz_dub': audio_cz,
        'cz_sub': subtitles_cz,
        'original': original,
        'unknown': labels == ['Jazyk neuveden']
    }


def audio_language_info(filename):
    """Infer audio languages from clear filename hints; this is not stream inspection."""
    value = normalize_filename(filename)
    words = set(value.split())
    has_subtitle_marker = bool(words.intersection({
        'sub', 'subs', 'subtitle', 'subtitles', 'titulky'
    }))
    cz = (
        any(marker in value for marker in (
            'cz dabing', 'czech dub', 'cz audio', 'czech audio',
            'cz dab', 'cesky dabing'
        )) or
        (bool(words.intersection({'cz', 'cze', 'czech', 'cesky'})) and not has_subtitle_marker)
    )
    en = (
        any(marker in value for marker in (
            'english audio', 'eng audio', 'en audio',
            'english dub', 'eng dub'
        )) or
        (bool(words.intersection({'eng', 'english'})) and not has_subtitle_marker)
    )
    # Dual/multi audio is only useful for classification when a language is named too.
    return {'languages': (['cz'] if cz else []) + (['en'] if en else [])}


def file_language_label(filename):
    return ' • '.join(file_language_info(filename)['labels'])


def language_filter_mode():
    try:
        return int(ADDON.getSetting('language_filter') or '0')
    except (TypeError, ValueError):
        return 0


def language_sort_key(item):
    info = file_language_info(item.get('name', ''))
    # Preferred order: Czech dubbing, original with Czech subtitles,
    # original audio, other known variants, then unknown.
    if info['cz_dub']:
        priority = 0
    elif info['original'] and info['cz_sub']:
        priority = 1
    elif info['original']:
        priority = 2
    elif info['cz_sub']:
        priority = 3
    elif not info['unknown']:
        priority = 4
    else:
        priority = 5
    return (priority, -int(item.get('_score', 0)), -int(item.get('size') or 0))


def filter_language_variants(items):
    mode = language_filter_mode()
    if mode == 0:
        return items
    filtered = []
    for item in items:
        info = file_language_info(item.get('name', ''))
        if mode == 1 and info['cz_dub']:
            filtered.append(item)
        elif mode == 2 and info['cz_sub']:
            filtered.append(item)
        elif mode == 3 and info['original'] and info['cz_sub']:
            filtered.append(item)
        elif mode == 4 and info['original']:
            filtered.append(item)
    return filtered


def availability(title, year='', tmdb_id='', media_type='movie', original_title=''):
    try:
        api = webshare()
        if not api: return xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
        page_size = max(10, min(100, int(ADDON.getSetting('page_size') or '30')))
        search_titles = []
        for candidate in (title, original_title):
            candidate = (candidate or '').strip()
            if candidate and candidate.casefold() not in [x.casefold() for x in search_titles]:
                search_titles.append(candidate)
        found = {}
        for candidate in search_titles:
            query = candidate + (' ' + year if year else '')
            results = api.search(query, 0, page_size, 'recent')
            for item in results:
                ident = item.get('ident')
                if not ident:
                    continue
                score = title_match_score(item.get('name', ''), candidate, year)
                if score <= 0:
                    continue
                previous = found.get(ident)
                if previous is None or score > previous['_score']:
                    item['_score'] = score
                    found[ident] = item
        ranked = sorted(found.values(), key=language_sort_key)
        ranked = filter_language_variants(ranked)
        ranked = ranked[:25]
        if not ranked:
            xbmcgui.Dialog().ok('Filmflix', 'Ve Webshare nebyl nalezen soubor s dostatečnou shodou názvu%s. Zkus později ruční vyhledávání.' % ((' a roku ' + year) if year else ''))
            return xbmcplugin.endOfDirectory(HANDLE, succeeded=True)
        for f in ranked:
            name = f['name']
            language = file_language_label(name)
            li = xbmcgui.ListItem(label='%s  [COLOR grey]%s • %s[/COLOR]' % (name, human_size(f['size']), language))
            li.setInfo('video', {'title': name, 'plot': 'Jazykové informace podle názvu souboru: %s' % language, 'mediatype': 'video'})
            li.setProperty('IsPlayable', 'true')
            li.setArt({'thumb': f['img'] or 'DefaultVideo.png', 'icon': 'DefaultVideo.png'})
            xbmcplugin.addDirectoryItem(HANDLE, url_for(mode='play', ident=f['ident'], name=name, tmdb_id=tmdb_id, kind=media_type), li, False)
        xbmcplugin.endOfDirectory(HANDLE)
    except Exception as exc:
        xbmcgui.Dialog().ok('Filmflix', 'Vyhledání ve Webshare: %s' % exc)
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)

def direct_search():
    query = keyboard('Hledat soubor ve Webshare')
    if not query: return xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
    try:
        api = webshare()
        if not api: return xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
        results = api.search(query, 0, max(10, min(100, int(ADDON.getSetting('page_size') or '30'))), 'recent')
        for f in results:
            li = xbmcgui.ListItem(label='%s  [COLOR grey]%s[/COLOR]' % (f['name'], human_size(f['size'])))
            li.setInfo('video', {'title': f['name'], 'mediatype': 'video'})
            li.setProperty('IsPlayable', 'true')
            xbmcplugin.addDirectoryItem(HANDLE, url_for(mode='play', ident=f['ident'], name=f['name']), li, False)
        xbmcplugin.endOfDirectory(HANDLE)
    except Exception as exc:
        xbmcgui.Dialog().ok('Filmflix', str(exc))
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)

def play(ident, name, tmdb_id='', media_type='movie'):
    try:
        api = webshare()
        if not api: return
        link = api.file_link(ident)
        if not link: raise WebshareError('Webshare neposkytlo streamovací odkaz.')
        item = xbmcgui.ListItem(path=link)
        item.setInfo('video', {'title': name, 'mediatype': 'video'})
        xbmcplugin.setResolvedUrl(HANDLE, True, item)
    except Exception as exc:
        xbmcgui.Dialog().ok('Filmflix', 'Přehrávání: %s' % exc)
        xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())

def favorites():
    try:
        api = cloud(True)
        if not api: return xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
        rows = api.favorites()
        all_titles = api.catalog(None, 1000)
        by_key = {(str(x.get('tmdb_id')), x.get('media_type')): x for x in all_titles}
        for fav in rows:
            movie = by_key.get((str(fav.get('tmdb_id')), fav.get('media_type')))
            if not movie: continue
            title = movie.get('title') or 'Titul'
            li = xbmcgui.ListItem(label=title)
            li.setInfo('video', {'title': title, 'plot': movie.get('overview') or ''})
            if movie.get('poster_path'): li.setArt({'thumb': 'https://image.tmdb.org/t/p/w500' + movie['poster_path']})
            li.addContextMenuItems([('Odebrat z oblíbených', 'RunPlugin(%s)' % url_for(mode='remove_fav', tmdb_id=fav['tmdb_id'], kind=fav['media_type']))])
            xbmcplugin.addDirectoryItem(HANDLE, url_for(mode='availability', title=title, year=(movie.get('release_date') or '')[:4]), li, True)
        xbmcplugin.endOfDirectory(HANDLE)
    except Exception as exc:
        xbmcgui.Dialog().ok('Filmflix', 'Oblíbené: %s' % exc)
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)

def history():
    try:
        api = cloud(True)
        if not api: return xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
        rows = api.history()
        all_titles = api.catalog(None, 1000)
        by_key = {(str(x.get('tmdb_id')), x.get('media_type')): x for x in all_titles}
        for row in rows:
            movie = by_key.get((str(row.get('tmdb_id')), row.get('media_type')))
            if not movie: continue
            title = movie.get('title') or 'Titul'
            li = xbmcgui.ListItem(label=title)
            li.setInfo('video', {'title': title, 'plot': movie.get('overview') or ''})
            xbmcplugin.addDirectoryItem(HANDLE, url_for(mode='availability', title=title), li, True)
        xbmcplugin.endOfDirectory(HANDLE)
    except Exception as exc:
        xbmcgui.Dialog().ok('Filmflix', 'Historie: %s' % exc)
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)

def main():
    p = params(); mode = p.get('mode', 'home')
    if mode == 'home': home()
    elif mode == 'catalog': show_catalog(p.get('kind'), audio_filter=p.get('audio'))
    elif mode == 'ws_search': direct_search()
    elif mode == 'availability': availability(p.get('title', 'Video'), p.get('year', ''), p.get('tmdb_id', ''), p.get('kind', 'movie'), p.get('original_title', ''))
    elif mode == 'play': play(p.get('ident', ''), p.get('name', 'Video'), p.get('tmdb_id', ''), p.get('kind', 'movie'))
    elif mode == 'settings': ADDON.openSettings(); xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
    else: home()

if __name__ == '__main__': main()
