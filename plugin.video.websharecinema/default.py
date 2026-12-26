# -*- coding: utf-8 -*-
import sys, os, json, urllib.parse, re, unicodedata, datetime
import xbmc, xbmcaddon, xbmcgui, xbmcplugin, xbmcvfs
from resources.lib.webshare_broker import WebshareBroker, WebshareError, kodi_stream_url
from resources.lib.webshare import Webshare as LocalWebshare
from resources.lib import device
from resources.lib.supabase import Supabase, SupabaseError
from resources.lib.catalog import parse_episode_file, quality_label, canonical_genre, genres_from_entry, audio_languages_from_filename, recent_release_cutoff, recommended_movies, manual_series_files
from resources.lib import local_progress

ADDON = xbmcaddon.Addon()
DIRECTORY_ITEMS = set()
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

def webshare(force_login=False):
    """Use the secure Filmflix device session; connect only when no saved token exists."""
    api = WebshareBroker(
        device.get_device_key(),
        force_https=ADDON.getSettingBool('force_https')
    )
    username = ADDON.getSetting('webshare_username').strip()
    password = ADDON.getSetting('webshare_password')
    # Migrate credentials saved under the legacy setting IDs without exposing
    # a second set of fields in the settings dialog.
    if not username:
        username = ADDON.getSetting('username').strip()
        if username:
            ADDON.setSetting('webshare_username', username)
    if not password:
        password = ADDON.getSetting('password')
        if password:
            ADDON.setSetting('webshare_password', password)
    try:
        api.ensure_connected(username, password, force_login=force_login)
    except WebshareError as exc:
        if not username or not password:
            xbmcgui.Dialog().ok(
                'Filmflix',
                'Webshare není připojené. Zadej uživatelské jméno a heslo v Nastavení doplňku.'
            )
            ADDON.openSettings()
            return None
        raise
    return api


def webshare_local_playback():
    """Authenticate and resolve playback directly through Webshare from this Kodi device.

    Keep the broker for catalogue/search operations. Playback deliberately uses
    the established local Webshare API flow: its own login token, user_data
    verification and file_download link request. The broker video_stream token
    flow returned URLs that Webshare rejected with error=UNKNOWN/403.
    """
    username = ADDON.getSetting('webshare_username').strip()
    password = ADDON.getSetting('webshare_password')
    # Preserve credentials saved by older Filmflix releases.
    if not username:
        username = ADDON.getSetting('username').strip()
        if username:
            ADDON.setSetting('webshare_username', username)
    if not password:
        password = ADDON.getSetting('password')
        if password:
            ADDON.setSetting('webshare_password', password)
    if not username or not password:
        xbmcgui.Dialog().ok(
            'Filmflix',
            'Pro přehrávání zadej uživatelské jméno a heslo Webshare v Nastavení doplňku.'
        )
        ADDON.openSettings()
        return None

    api = LocalWebshare(
        username, password, keep=True,
        force_https=ADDON.getSettingBool('force_https')
    )
    api.login()
    profile = api.user_data()
    vip = (profile.findtext('vip') or 'unknown').strip()
    xbmc.log(
        'Filmflix playback: local Webshare session verified; VIP=%s' % vip,
        xbmc.LOGINFO
    )
    return api


def params():
    return dict(urllib.parse.parse_qsl(sys.argv[2][1:]))

def url_for(**kwargs):
    return BASE + '?' + urllib.parse.urlencode(kwargs)

def folder(label, mode, **kwargs):
    # Keep Kodi's native white text and default folder artwork.
    key = (label, mode, tuple(sorted(kwargs.items())))
    if key in DIRECTORY_ITEMS:
        return
    DIRECTORY_ITEMS.add(key)
    item = xbmcgui.ListItem(label=label)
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
    folder('FILMY', 'films')
    folder('SERIÁLY', 'series')
    folder('ROZEHRANÉ FILMY', 'continue_movies')
    folder('ROZEHRANÉ SERIÁLY', 'continue_series')
    folder('VYHLEDAT VE WEBSHARE', 'ws_search')
    folder('OBLÍBENÉ', 'favorites')
    folder('HISTORIE', 'history')
    folder('NASTAVENÍ', 'settings')
    xbmcplugin.endOfDirectory(HANDLE, succeeded=True, cacheToDisc=False)


def films_menu():
    xbmcplugin.setContent(HANDLE, 'videos')
    folder('Všechny filmy', 'catalog', kind='movie')
    folder('NEJLÉPE HODNOCENÉ CZ/SK', 'catalog', kind='movie', audio='cz', sort='rating', production='all')
    folder('NEJLÉPE HODNOCENÉ ENG', 'catalog', kind='movie', audio='en', sort='rating')
    folder('Dabované novinky', 'news', audio='cz')
    folder('Novinky Mix', 'news')
    folder('Filmy s českým dabingem', 'catalog', kind='movie', audio='cz')
    folder('Cizojazyčné filmy', 'catalog', kind='movie', audio='en')
    folder('CZ/SK produkce', 'catalog', kind='movie', production='czsk')
    folder('Podle žánru', 'genres', kind='movie')
    folder('Podle roku', 'years', kind='movie')
    xbmcplugin.endOfDirectory(HANDLE, succeeded=True, cacheToDisc=False)

def series_menu():
    xbmcplugin.setContent(HANDLE, 'tvshows')
    folder('Všechny seriály', 'catalog', kind='tv')
    folder('Novinky CZ', 'news', kind='tv', audio='cz')
    folder('České znění', 'catalog', kind='tv', audio='cz')
    folder('Anglické znění', 'catalog', kind='tv', audio='en')
    folder('Seriály podle žánru', 'genres', kind='tv')
    xbmcplugin.endOfDirectory(HANDLE, succeeded=True, cacheToDisc=False)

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

def genre_menu(media_type, audio_filter=None):
    try:
        items = [entry for entry in Supabase().catalog(media_type, 5000, audio_filter)
                 if not is_czsk_production(entry)]
        names = sorted(set(canonical_genre(name) for entry in items
                           for name in genres_from_entry(entry)), key=lambda value: value.casefold())
        for name in names:
            folder(name, 'catalog', kind=media_type, audio=audio_filter or '', genre=name)
        xbmcplugin.endOfDirectory(HANDLE)
    except Exception as exc:
        xbmcgui.Dialog().ok('Filmflix', 'Žánry: %s' % exc)
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)

def year_menu(media_type='movie'):
    try:
        items = [entry for entry in Supabase().catalog(media_type, 5000)
                 if not is_czsk_production(entry)]
        years = sorted(set((entry.get('release_date') or '')[:4]
                           for entry in items
                           if (entry.get('release_date') or '')[:4].isdigit()), reverse=True)
        for year in years:
            count = sum(1 for entry in items if (entry.get('release_date') or '')[:4] == year)
            folder('%s  (%d)' % (year, count), 'year_languages', kind=media_type, year=year)
        xbmcplugin.endOfDirectory(HANDLE, succeeded=True)
    except Exception as exc:
        xbmcgui.Dialog().ok('Filmflix', 'Roky: %s' % exc)
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)


def year_language_menu(year, media_type='movie'):
    folder('CZ – český dabing', 'catalog', kind=media_type, year=year, audio='cz')
    folder('Původní jazyk', 'catalog', kind=media_type, year=year, audio='original')
    xbmcplugin.endOfDirectory(HANDLE, succeeded=True)


def is_czsk_production(entry):
    metadata = entry.get('metadata') or {}
    tags = metadata.get('catalog_tags') or []
    countries = metadata.get('original_country') or []
    if isinstance(tags, str):
        tags = [tags]
    if isinstance(countries, str):
        countries = [countries]
    production_tags = {'czech_production', 'slovak_production', 'czechoslovak_production'}
    production_countries = {'CZ', 'SK', 'XC'}
    normalized_tags = {str(tag).strip().lower() for tag in tags}
    normalized_countries = {str(country).strip().upper() for country in countries}
    return bool(production_tags.intersection(normalized_tags)
                or production_countries.intersection(normalized_countries))


def show_catalog(media_type=None, search=None, audio_filter=None, genre=None, year=None, sort='release', news=False, production=None):
    try:
        items = Supabase().catalog(media_type, 5000, audio_filter, sort='release')
        # Czech/Slovak/Czechoslovak productions belong only in their dedicated category.
        if production == 'czsk':
            items = [entry for entry in items if is_czsk_production(entry)]
        elif production != 'all':
            items = [entry for entry in items if not is_czsk_production(entry)]
        if sort == 'rating':
            items = recommended_movies(items)
        if search:
            needle = search.casefold()
            items = [x for x in items if needle in (x.get('title') or '').casefold()
                     or needle in (x.get('original_title') or '').casefold()]
        if genre:
            wanted = canonical_genre(genre)
            items = [x for x in items if wanted in [canonical_genre(g) for g in genres_from_entry(x)]]
        if year:
            items = [x for x in items if (x.get('release_date') or '')[:4] == str(year)]
        if news:
            # Rolling three calendar months based on the actual release date.
            today = datetime.date.today()
            cutoff = recent_release_cutoff(today, months=3)
            recent = []
            for entry in items:
                try:
                    released = datetime.date.fromisoformat((entry.get('release_date') or '')[:10])
                except (TypeError, ValueError):
                    continue
                if cutoff <= released <= today:
                    recent.append(entry)
            items = recent
            sort = 'release'
        if sort == 'rating':
            items.sort(key=lambda x: float(x.get('vote_average') or 0), reverse=True)
        elif sort == 'release':
            items.sort(key=lambda x: (x.get('release_date') or ''), reverse=True)
        else:
            items.sort(key=lambda x: (x.get('created_at') or ''), reverse=True)
        # Use the Kodi video-rating constant when available. Some Kodi builds
        # do not expose SORT_METHOD_RATING and would abort catalog loading.
        # Keep Kodi's default catalog order aligned with the release-date order.
        premiered_sort = getattr(xbmcplugin, 'SORT_METHOD_PREMIERED', None)
        if premiered_sort is not None:
            xbmcplugin.addSortMethod(HANDLE, premiered_sort)
        for movie in items:
            title = display_title(movie)
            year = (movie.get('release_date') or '')[:4]
            genres = genres_from_entry(movie)
            # TMDB's Animation genre is shown explicitly in the visible label.
            display_genres = genres[:3]
            if 'Animovaný' in genres and 'Animovaný' not in display_genres:
                display_genres = display_genres[:2] + ['Animovaný']
            genre_text = ', '.join(display_genres)
            runtime = int(movie.get('runtime_minutes') or 0)
            if runtime > 0:
                hours, minutes = divmod(runtime, 60)
                runtime_text = ('%d h %02d min' % (hours, minutes)) if hours else ('%d min' % minutes)
            else:
                runtime_text = ''
            if runtime > 0 and movie.get('media_type') == 'tv':
                runtime_text += ' / epizoda'
            label_parts = [title + (' (%s)' % year if year else '')]
            if genre_text:
                label_parts.append(genre_text)
            if runtime_text:
                label_parts.append(runtime_text)
            label = '  •  '.join(label_parts)
            li = xbmcgui.ListItem(label=label)
            li.setInfo('video', {'title': title, 'plot': movie.get('overview') or '',
                'year': int(year) if year.isdigit() else 0,
                'mediatype': 'movie' if movie.get('media_type') == 'movie' else 'tvshow',
                'genre': genres, 'duration': runtime * 60,
                'rating': movie.get('vote_average') or 0,
                'premiered': movie.get('release_date') or '',
                'dateadded': movie.get('created_at') or ''})
            poster = movie.get('poster_path')
            art = (poster if str(poster).startswith(('http://', 'https://')) else 'https://image.tmdb.org/t/p/w500' + poster) if poster else 'DefaultVideo.png'
            backdrop = movie.get('backdrop_path')
            fanart = (backdrop if str(backdrop).startswith(('http://', 'https://')) else 'https://image.tmdb.org/t/p/w1280' + backdrop) if backdrop else art
            li.setArt({'thumb': art, 'poster': art, 'fanart': fanart})
            li.setProperty('IsPlayable', 'false')
            li.addContextMenuItems([
                ('Přidat do oblíbených', 'RunPlugin(%s)' % url_for(
                    mode='add_fav', tmdb_id=movie['tmdb_id'], kind=movie['media_type']))
            ])
            xbmcplugin.addDirectoryItem(HANDLE, url_for(mode='availability',
                tmdb_id=movie['tmdb_id'], kind=movie['media_type'], title=title,
                original_title=movie.get('original_title') or '', year=year,
                audio=audio_filter or ''), li, True)
        xbmcplugin.endOfDirectory(HANDLE, succeeded=True)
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
    subtitle_words = words.intersection({'sub', 'subs', 'subtitle', 'subtitles', 'titulky'})
    cz_words = words.intersection({'cz', 'cze', 'czech', 'cesky'})
    en_words = words.intersection({'en', 'eng', 'english'})
    subtitles_cz = any(token in value for token in (
        'cz titulky', 'czech subtitles', 'cze subs', 'cz sub',
        'czsub', 'titulky cz', 'czech sub'
    )) or bool(cz_words and subtitle_words)
    subtitles_en = any(token in value for token in (
        'en titulky', 'english subtitles', 'eng subs', 'en sub', 'eng sub'
    )) or bool(en_words and subtitle_words)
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
    english_audio = bool(words.intersection({'englishaudio', 'engaudio'})) or 'english audio' in value or bool(en_words and not subtitles_en)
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
    return {'languages': audio_languages_from_filename(filename)}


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


def show_quality_files(files, title, tmdb_id='', media_type='movie', season=None, episode=None):
    if not files:
        xbmcgui.Dialog().ok('Filmflix', 'Pro tento titul nebyl nalezen žádný odpovídající soubor.')
        return
    groups = {}
    for item in files:
        groups.setdefault(quality_label(item.get('name', '')), []).append(item)
    order = ['4K UHD', '1080p Full HD', '720p HD', 'SD', 'Neurčeno']
    qualities = [value for value in order if value in groups]
    if len(qualities) > 1:
        quality_labels = ['[COLOR red]4K UHD[/COLOR]' if value == '4K UHD' else value
                          for value in qualities]
        selected = xbmcgui.Dialog().select('Dostupná kvalita – ' + title, quality_labels)
        if selected < 0:
            return
        chosen_quality = qualities[selected]
    else:
        chosen_quality = qualities[0]
    # Let the user choose from up to five largest files in the selected
    # quality. Keep the actual file picker so a broken/undesired largest
    # encode can be skipped manually.
    chosen_files = sorted(
        groups[chosen_quality],
        key=lambda x: int(x.get('size') or 0),
        reverse=True
    )[:5]
    # A resolved stream must be returned from its own playable plugin URL.
    # Calling play()/setResolvedUrl directly from this directory-listing
    # invocation does not give Kodi a playable item to resolve. Add the
    # selected files as playable entries instead; Kodi will invoke mode=play
    # separately when the user clicks one.
    for item in chosen_files:
        name = item.get('name') or title
        file_size = int(item.get('size') or 0)
        label = name
        if file_size > 0:
            label = '%s  [COLOR grey]%s[/COLOR]' % (name, human_size(file_size))
        li = xbmcgui.ListItem(label=label)
        li.setInfo('video', {'title': name, 'mediatype': 'video'})
        li.setArt({'thumb': item.get('img') or 'DefaultVideo.png'})
        li.setProperty('IsPlayable', 'true')
        xbmcplugin.addDirectoryItem(
            HANDLE,
            url_for(mode='play', ident=item['ident'], name=name,
                    tmdb_id=tmdb_id, kind=media_type, season=season if season is not None else '',
                    episode=episode if episode is not None else '', catalog_title=title),
            li,
            False
        )
    xbmcplugin.endOfDirectory(HANDLE, succeeded=True)
    return True

def series_cache_path(tmdb_id, title):
    profile = xbmcvfs.translatePath(ADDON.getAddonInfo('profile'))
    xbmcvfs.mkdirs(profile)
    safe_id = str(tmdb_id or re.sub(r'[^a-z0-9]+', '_', title.casefold()))
    return os.path.join(profile, 'series_%s.json' % safe_id)

def series_seasons(title, original_title='', tmdb_id='', audio_filter=''):
    try:
        # Resolve the exact catalogue row first. If this lookup fails, do not
        # fall through to a broad Webshare search that can mix unrelated files.
        catalog_item = None
        if tmdb_id:
            try:
                catalog_item = Supabase().catalog_title(tmdb_id, 'tv')
            except Exception as lookup_error:
                xbmc.log('Filmflix series catalogue lookup failed: %s' % lookup_error,
                         xbmc.LOGERROR)
                xbmcgui.Dialog().ok(
                    'Filmflix',
                    'Nepodařilo se ověřit záznam seriálu ve společném katalogu. '
                    'Vyhledávání souborů bylo zastaveno, aby se nezobrazily cizí epizody.'
                )
                return xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
            if not catalog_item:
                xbmcgui.Dialog().ok(
                    'Filmflix',
                    'Seriál nebyl nalezen ve společném katalogu. '
                    'Vyhledávání ve Webshare bylo zastaveno, aby se nepřiřadily nesouvisející soubory.'
                )
                return xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
            metadata = catalog_item.get('metadata') or {}
            manual_episodes = metadata.get('custom_webshare_episodes')
            # Presence of this field means the episode list is curated, even
            # when empty. Never replace a curated list with broad title search.
            if isinstance(manual_episodes, list):
                poster = catalog_item.get('poster_path') or 'DefaultVideo.png'
                manual_files = manual_series_files(title, manual_episodes, audio_filter, poster)
                if not manual_files:
                    xbmcgui.Dialog().ok(
                        'Filmflix',
                        'Tento seriál má ručně spravovaný seznam epizod, '
                        'ale žádný z uložených odkazů neodpovídá zvolenému jazyku.'
                    )
                    return xbmcplugin.endOfDirectory(HANDLE, succeeded=True)
                cache = {
                    'tmdb_id': str(tmdb_id), 'title': title,
                    'original_title': original_title,
                    'fetched_at': datetime.datetime.now().timestamp(),
                    'manual': True, 'files': manual_files
                }
                with open(series_cache_path(tmdb_id, title), 'w', encoding='utf-8') as stream:
                    json.dump(cache, stream, ensure_ascii=False)
                seasons = sorted(set(int(x['_episode'][0]) for x in manual_files))
                for season in seasons:
                    count = len(set(int(x['_episode'][1]) for x in manual_files
                                    if int(x['_episode'][0]) == season))
                    label = 'Speciály' if season == 0 else 'Řada %02d' % season
                    folder('%s  (%d epizod)' % (label, count), 'season',
                           season=season, title=title, original_title=original_title,
                           tmdb_id=tmdb_id, audio=audio_filter or '')
                xbmc.log(
                    'Filmflix manual series catalogue: tmdb_id=%s episodes=%d files=%d' %
                    (tmdb_id, len(set(tuple(x['_episode'][:2]) for x in manual_files)),
                     len(manual_files)), xbmc.LOGINFO
                )
                xbmcplugin.endOfDirectory(HANDLE, succeeded=True)
                return

        # Automatic discovery is reserved for catalogue entries without a
        # curated episode list. Search one bounded page per title and require
        # a strong title match before accepting an episode.
        api = webshare()
        if not api:
            return xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
        candidates = []
        for candidate in (title, original_title):
            candidate = (candidate or '').strip()
            if candidate and candidate.casefold() not in [x.casefold() for x in candidates]:
                candidates.append(candidate)
        found, searched = {}, 0
        for candidate in candidates:
            results = api.search(candidate, 0, 100, 'recent')
            searched += len(results)
            for item in results:
                ident = item.get('ident')
                parsed = parse_episode_file(item.get('name', ''))
                if not ident or not parsed:
                    continue
                score = title_match_score(item.get('name', ''), candidate)
                if score < 90:
                    continue
                if audio_filter and audio_filter not in audio_language_info(item.get('name', '')).get('languages', []):
                    continue
                item['_episode'] = list(parsed)
                item['_score'] = score
                found[ident] = item
        xbmc.log(
            'Filmflix automatic series search: tmdb_id=%s candidates=%d searched=%d accepted=%d' %
            (tmdb_id or 'none', len(candidates), searched, len(found)), xbmc.LOGINFO
        )
        if not found:
            xbmcgui.Dialog().ok('Filmflix', 'Nenašel jsem přesně odpovídající epizody. Zkus ruční vyhledávání ve Webshare.')
            return xbmcplugin.endOfDirectory(HANDLE, succeeded=True)
        cache = {'tmdb_id': str(tmdb_id), 'title': title, 'original_title': original_title,
                 'fetched_at': datetime.datetime.now().timestamp(),
                 'manual': False, 'files': list(found.values())}
        with open(series_cache_path(tmdb_id, title), 'w', encoding='utf-8') as stream:
            json.dump(cache, stream, ensure_ascii=False)
        seasons = sorted(set(int(x['_episode'][0]) for x in found.values()))
        for season in seasons:
            count = len(set(int(x['_episode'][1]) for x in found.values()
                            if int(x['_episode'][0]) == season))
            label = 'Speciály' if season == 0 else 'Řada %02d' % season
            folder('%s  (%d epizod)' % (label, count), 'season',
                   season=season, title=title, original_title=original_title,
                   tmdb_id=tmdb_id, audio=audio_filter or '')
        xbmcplugin.endOfDirectory(HANDLE, succeeded=True)
    except Exception as exc:
        xbmcgui.Dialog().ok('Filmflix', 'Seriál: %s' % exc)
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)

def load_series_cache(tmdb_id, title):
    path = series_cache_path(tmdb_id, title)
    try:
        with open(path, 'r', encoding='utf-8') as stream:
            cache = json.load(stream)
        if datetime.datetime.now().timestamp() - float(cache.get('fetched_at', 0)) > 6 * 3600:
            return None
        return cache
    except Exception:
        return None

def show_season(season, title, tmdb_id='', audio_filter='', original_title=''):
    try:
        cache = load_series_cache(tmdb_id, title)
        if not cache:
            return series_seasons(title, original_title or (cache or {}).get('original_title', ''), tmdb_id, audio_filter)
        files = [x for x in cache.get('files', [])
                 if x.get('_episode') and int(x['_episode'][0]) == int(season)]
        grouped = {}
        for item in files:
            grouped.setdefault(int(item['_episode'][1]), []).append(item)
        tmdb_episodes = {}
        if tmdb_id:
            try:
                metadata = Supabase().episode_metadata(tmdb_id, season)
                tmdb_episodes = {int(x.get('episode_number')): x
                    for x in metadata.get('episodes', []) if x.get('episode_number')}
            except Exception:
                tmdb_episodes = {}
        xbmcplugin.setContent(HANDLE, 'episodes')
        for number, variants in sorted(grouped.items()):
            parsed = variants[0]['_episode']
            meta = tmdb_episodes.get(number, {})
            episode_title = (parsed[2] or 'Epizoda %02d' % number) if variants[0].get('_manual') else (meta.get('name') or parsed[2] or 'Epizoda %02d' % number)
            label = 'S%02dE%02d – %s' % (int(season), number, episode_title)
            air_date = meta.get('air_date') or ''
            plot = meta.get('overview') or ''
            li = xbmcgui.ListItem(label=label)
            li.setInfo('video', {'title': episode_title, 'plot': plot,
                'premiered': air_date, 'season': int(season),
                'episode': number, 'mediatype': 'episode'})
            li.setArt({'thumb': variants[0].get('img') or 'DefaultVideo.png'})
            li.setProperty('IsPlayable', 'false')
            xbmcplugin.addDirectoryItem(HANDLE, url_for(mode='episode_quality',
                season=season, episode=number, title=title, tmdb_id=tmdb_id,
                audio=audio_filter or ''), li, True)
        xbmcplugin.endOfDirectory(HANDLE, succeeded=True)
    except Exception as exc:
        xbmcgui.Dialog().ok('Filmflix', 'Epizody: %s' % exc)
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)

def episode_quality(season, episode, title, tmdb_id='', audio_filter=''):
    try:
        cache = load_series_cache(tmdb_id, title)
        if not cache:
            xbmcgui.Dialog().ok('Filmflix', 'Seznam epizod vypršel. Otevři seriál znovu.')
            return xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
        files = [x for x in cache.get('files', [])
                 if x.get('_episode') and int(x['_episode'][0]) == int(season)
                 and int(x['_episode'][1]) == int(episode)]
        if audio_filter:
            files = [x for x in files if audio_filter in
                     audio_language_info(x.get('name', '')).get('languages', [])]
        if show_quality_files(files, '%s S%02dE%02d' % (title, int(season), int(episode)),
                               tmdb_id, 'tv', season, episode):
            return
        xbmcplugin.endOfDirectory(HANDLE, succeeded=True)
    except Exception as exc:
        xbmcgui.Dialog().ok('Filmflix', 'Výběr epizody: %s' % exc)
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)

def availability(title, year='', tmdb_id='', media_type='movie',
                 original_title='', audio_filter=''):
    if tmdb_id:
        try:
            catalog_rows = Supabase().catalog(media_type, 5000)
            custom = next((x for x in catalog_rows if str(x.get('tmdb_id')) == str(tmdb_id) and x.get('media_type') == media_type), None)
            custom_ident = ((custom or {}).get('metadata') or {}).get('custom_webshare_ident')
            if custom_ident:
                li = xbmcgui.ListItem(label='Přehrát vlastní soubor ve Webshare')
                li.setInfo('video', {'title': title, 'mediatype': 'episode' if media_type == 'tv' else 'movie'})
                li.setArt({'thumb': (custom or {}).get('poster_path') or 'DefaultVideo.png'})
                li.setProperty('IsPlayable', 'true')
                xbmcplugin.addDirectoryItem(HANDLE, url_for(mode='play', ident=custom_ident, name=title, tmdb_id=tmdb_id, kind=media_type, catalog_title=title), li, False)
                xbmcplugin.endOfDirectory(HANDLE, succeeded=True)
                return
        except Exception as custom_error:
            xbmc.log('Filmflix custom stream lookup: %s' % custom_error, xbmc.LOGWARNING)
    if media_type == 'tv':
        return series_seasons(title, original_title, tmdb_id, audio_filter)
    try:
        api = webshare()
        if not api:
            return xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
        page_size = max(10, min(100, int(ADDON.getSetting('page_size') or '30')))
        candidates = []
        for candidate in (title, original_title):
            candidate = (candidate or '').strip()
            if candidate and candidate.casefold() not in [x.casefold() for x in candidates]:
                candidates.append(candidate)
        found = {}
        for candidate in candidates:
            query = candidate + (' ' + year if year else '')
            for offset in (0, page_size, page_size * 2):
                results = api.search(query, offset, page_size, 'recent')
                if not results:
                    break
                for item in results:
                    ident = item.get('ident')
                    if not ident:
                        continue
                    score = title_match_score(item.get('name', ''), candidate, year)
                    if score <= 0:
                        continue
                    item['_score'] = score
                    found[ident] = item
                if len(results) < page_size:
                    break
        ranked = sorted(found.values(), key=language_sort_key)
        ranked = filter_language_variants(ranked)
        if audio_filter:
            ranked = [x for x in ranked if audio_filter in
                      audio_language_info(x.get('name', '')).get('languages', [])]
        if show_quality_files(ranked, title, tmdb_id, media_type):
            return
        xbmcplugin.endOfDirectory(HANDLE, succeeded=True)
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

def continue_watching(media_type=None):
    try:
        rows = local_progress.list_all()
        if media_type:
            rows = [row for row in rows if row.get('media_type') == media_type]
        xbmcplugin.setContent(HANDLE, 'episodes' if media_type == 'tv' else 'movies')
        for row in rows:
            title = row.get('title') or 'Titul %s' % row.get('tmdb_id')
            season, episode = row.get('season_number'), row.get('episode_number')
            position = int(row.get('position_seconds') or 0)
            duration = int(row.get('duration_seconds') or 0)
            pct = int(position * 100 / duration) if duration > 0 else 0
            if row.get('media_type') == 'tv' and season is not None and episode is not None:
                label = '%s  •  S%02dE%02d  •  %d %%' % (title, int(season), int(episode), pct)
                target = url_for(mode='episode_quality', season=season, episode=episode,
                                 title=title, original_title=row.get('original_title') or '',
                                 tmdb_id=row['tmdb_id'])
            else:
                label = '%s  •  %d %%' % (title, pct)
                target = url_for(mode='availability', title=title,
                                 original_title=row.get('original_title') or '',
                                 year=row.get('year') or '', tmdb_id=row['tmdb_id'],
                                 kind=row.get('media_type') or 'movie')
            li = xbmcgui.ListItem(label=label)
            li.setInfo('video', {'title': title})
            li.addContextMenuItems([('Odebrat z rozehraných', 'RunPlugin(%s)' % url_for(
                mode='clear_progress', tmdb_id=row['tmdb_id'], kind=row['media_type'],
                season=season if season is not None else '', episode=episode if episode is not None else ''))])
            xbmcplugin.addDirectoryItem(HANDLE, target, li, True)
        if not rows:
            xbmcgui.Dialog().notification('Filmflix', 'Zatím tu nic rozehraného není.', xbmcgui.NOTIFICATION_INFO, 4000)
        xbmcplugin.endOfDirectory(HANDLE, succeeded=True)
    except Exception as exc:
        xbmcgui.Dialog().ok('Filmflix', 'Rozehrané: %s' % exc)
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)

def clear_progress(tmdb_id, media_type, season=None, episode=None):
    try:
        local_progress.delete(tmdb_id, media_type, season, episode)
        notify('Položka byla odebrána z rozehraných')
    except Exception as exc:
        xbmcgui.Dialog().ok('Filmflix', 'Odebrání: %s' % exc)



def play(ident, name, tmdb_id='', media_type='movie', season='', episode='', catalog_title=''):
    """Resolve a selected Webshare file and expose TMDB identity to local progress tracking."""
    try:
        if not ident:
            raise WebshareError('Chybí identifikátor souboru Webshare.')
        api = webshare_local_playback()
        if not api:
            xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
            return
        # Refresh the Webshare session from the credentials saved in this Kodi
        # installation before resolving the short-lived stream URL.
        # Cloud history is optional; local playback must continue even if cloud is unavailable.
        try:
            cloud_api = cloud(required=False)
            if cloud_api:
                cloud_api.add_history(tmdb_id, media_type)
        except Exception as history_error:
            xbmc.log('Filmflix history update failed: %s' % history_error, xbmc.LOGWARNING)
        link = api.file_link(ident)
        if not link:
            raise WebshareError('Webshare neposkytlo streamovací odkaz.')

        # Validate the resolved URL and record only non-sensitive diagnostics.
        # Never write the full URL or its query string to kodi.log (the query
        # may contain a temporary access token).
        parsed_link = urllib.parse.urlsplit(link)
        if parsed_link.scheme not in ('http', 'https') or not parsed_link.hostname:
            raise WebshareError('Webshare vrátilo neplatný streamovací odkaz.')
        stream_host = parsed_link.hostname
        stream_ext = os.path.splitext(parsed_link.path)[1].lower() or '(bez-pripony)'
        xbmc.log('Filmflix playback: stream resolved host=%s scheme=%s port=%s ext=%s url_length=%d query_present=%s' % (
            stream_host, parsed_link.scheme, parsed_link.port or 'default', stream_ext,
            len(link), bool(parsed_link.query)), xbmc.LOGINFO)

        # Resolve the short-lived Webshare URL directly from this Kodi device.
        item = xbmcgui.ListItem(path=kodi_stream_url(link))
        # Webshare stream hosts may not answer HTTP HEAD consistently. Kodi's
        # automatic content lookup can therefore fail before playback starts.
        # Use the original Webshare filename to set MIME when possible and
        # disable the extra HEAD lookup; the actual stream GET remains native.
        import mimetypes
        guessed_mime, _encoding = mimetypes.guess_type(name or '')
        if guessed_mime:
            item.setMimeType(guessed_mime)
        item.setContentLookup(False)
        display_name = catalog_title or name or 'Video'
        item.setInfo('video', {
            'title': display_name,
            'originaltitle': name or display_name,
            'mediatype': 'episode' if media_type == 'tv' else 'movie'
        })
        item.setProperty('IsPlayable', 'true')

        # The stream URL replaces the plugin URL during playback. Store the
        # TMDB identity in Kodi's VideoInfoTag so service.py can track progress.
        try:
            tag = item.getVideoInfoTag()
            tag.setTitle(display_name)
            tag.setOriginalTitle(name or display_name)
            tag.setMediaType('episode' if media_type == 'tv' else 'movie')
            if tmdb_id:
                tag.setUniqueID(str(tmdb_id), 'tmdb')
            if str(season).isdigit():
                tag.setSeason(int(season))
            if str(episode).isdigit():
                tag.setEpisode(int(episode))
        except Exception as tag_error:
            xbmc.log('Filmflix: nepodařilo se nastavit VideoInfoTag: %s' % tag_error,
                     xbmc.LOGWARNING)

        xbmcplugin.setResolvedUrl(HANDLE, True, item)
        xbmc.log('Filmflix playback: direct Webshare URL handed to Kodi; mime=%s content_lookup=disabled' % (guessed_mime or 'unknown'), xbmc.LOGINFO)
    except Exception as exc:
        # Avoid accidentally exposing signed URLs or credentials in logs.
        safe_error = re.sub(r'https?://\S+', '[URL REDACTED]', str(exc))
        xbmc.log('Filmflix playback error (%s): %s' % (type(exc).__name__, safe_error[:300]), xbmc.LOGERROR)
        xbmcgui.Dialog().ok('Filmflix', 'Přehrávání: %s' % exc)
        xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())

def add_favorite(tmdb_id, media_type):
    try:
        api = cloud(True)
        if not api: return
        api.add_favorite(tmdb_id, media_type)
        notify('Přidáno do oblíbených')
    except Exception as exc:
        xbmcgui.Dialog().ok('Filmflix', 'Oblíbené: %s' % exc)

def remove_favorite(tmdb_id, media_type):
    try:
        api = cloud(True)
        if not api: return
        api.remove_favorite(tmdb_id, media_type)
        notify('Odebráno z oblíbených')
        favorites()
    except Exception as exc:
        xbmcgui.Dialog().ok('Filmflix', 'Oblíbené: %s' % exc)

def favorites():
    try:
        api = cloud(True)
        if not api: return xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
        rows = api.favorites()
        all_titles = api.catalog(None, 5000)
        by_key = {(str(x.get('tmdb_id')), x.get('media_type')): x for x in all_titles}
        for fav in rows:
            movie = by_key.get((str(fav.get('tmdb_id')), fav.get('media_type')))
            if not movie: continue
            title = display_title(movie)
            kind = movie.get('media_type') or fav.get('media_type') or 'movie'
            year = (movie.get('release_date') or '')[:4]
            li = xbmcgui.ListItem(label=title)
            li.setInfo('video', {'title': title, 'plot': movie.get('overview') or ''})
            if movie.get('poster_path'):
                li.setArt({'thumb': 'https://image.tmdb.org/t/p/w500' + movie['poster_path']})
            li.addContextMenuItems([('Odebrat z oblíbených', 'RunPlugin(%s)' % url_for(
                mode='remove_fav', tmdb_id=fav['tmdb_id'], kind=kind))])
            xbmcplugin.addDirectoryItem(HANDLE, url_for(mode='availability',
                title=title, original_title=movie.get('original_title') or '',
                year=year, tmdb_id=fav['tmdb_id'], kind=kind), li, True)
        xbmcplugin.endOfDirectory(HANDLE, succeeded=True)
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
            xbmcplugin.addDirectoryItem(HANDLE, url_for(mode='availability',
                title=title, original_title=movie.get('original_title') or '',
                year=(movie.get('release_date') or '')[:4],
                tmdb_id=row['tmdb_id'], kind=row['media_type']), li, True)
        xbmcplugin.endOfDirectory(HANDLE)
    except Exception as exc:
        xbmcgui.Dialog().ok('Filmflix', 'Historie: %s' % exc)
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)

def main():
    p = params(); mode = p.get('mode', 'home')
    if mode == 'home': home()
    elif mode == 'films': films_menu()
    elif mode == 'series': series_menu()
    elif mode == 'continue_movies': continue_watching('movie')
    elif mode == 'continue_series': continue_watching('tv')
    elif mode == 'catalog': show_catalog(p.get('kind'), audio_filter=p.get('audio'), genre=p.get('genre'), year=p.get('year'), sort=p.get('sort', 'release'), production=p.get('production'))
    elif mode == 'news': show_catalog(p.get('kind', 'movie'), audio_filter=p.get('audio'), sort='release', news=True)
    elif mode == 'genres': genre_menu(p.get('kind'), p.get('audio'))
    elif mode == 'years': year_menu(p.get('kind', 'movie'))
    elif mode == 'year_languages': year_language_menu(p.get('year', ''), p.get('kind', 'movie'))
    elif mode == 'season': show_season(p.get('season', 1), p.get('title', 'Seriál'), p.get('tmdb_id', ''), p.get('audio', ''), p.get('original_title', ''))
    elif mode == 'episode_quality': episode_quality(p.get('season', 1), p.get('episode', 1), p.get('title', 'Seriál'), p.get('tmdb_id', ''), p.get('audio', ''))
    elif mode == 'ws_search': direct_search()
    elif mode == 'availability': availability(p.get('title', 'Video'), p.get('year', ''), p.get('tmdb_id', ''), p.get('kind', 'movie'), p.get('original_title', ''), p.get('audio', ''))
    elif mode == 'favorites': favorites()
    elif mode == 'history': history()
    elif mode == 'add_fav': add_favorite(p.get('tmdb_id'), p.get('kind', 'movie'))
    elif mode == 'remove_fav': remove_favorite(p.get('tmdb_id'), p.get('kind', 'movie'))
    elif mode == 'continue_watching': continue_watching()
    elif mode == 'clear_progress': clear_progress(p.get('tmdb_id'), p.get('kind', 'movie'), p.get('season') or None, p.get('episode') or None)
    elif mode == 'play': play(p.get('ident', ''), p.get('name', 'Video'), p.get('tmdb_id', ''), p.get('kind', 'movie'), p.get('season', ''), p.get('episode', ''), p.get('catalog_title', ''))

    elif mode == 'settings': ADDON.openSettings(); xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
    else: home()

if __name__ == '__main__': main()
