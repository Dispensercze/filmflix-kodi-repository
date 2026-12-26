# -*- coding: utf-8 -*-
"""Pure catalogue helpers used by Filmflix; deliberately independent of Kodi."""

import re
import unicodedata
import datetime

def recent_release_cutoff(today, months=6):
    """Return a calendar-month cutoff, clamping month-end dates safely."""
    import calendar
    month_index = today.year * 12 + today.month - 1 - int(months)
    year, month0 = divmod(month_index, 12)
    month = month0 + 1
    day = min(today.day, calendar.monthrange(year, month)[1])
    return datetime.date(year, month, day)



def recommended_movies(items, min_rating=7.3):
    """Return only well-rated feature films, ordered by TMDB rating."""
    selected = []
    for entry in items or []:
        if entry.get('media_type') != 'movie':
            continue
        try:
            rating = float(entry.get('vote_average') or 0)
        except (TypeError, ValueError):
            continue
        if rating >= float(min_rating):
            selected.append(entry)
    return sorted(
        selected,
        key=lambda entry: (
            float(entry.get('vote_average') or 0),
            str(entry.get('release_date') or '')
        ),
        reverse=True
    )


def _plain(value):
    value = unicodedata.normalize('NFKD', str(value or ''))
    value = ''.join(ch for ch in value if not unicodedata.combining(ch))
    return value.casefold()


def parse_episode_file(filename):
    """Return (season, episode, trailing_title) for common release patterns."""
    value = str(filename or '')
    patterns = (
        r'(?i)(?:^|[ ._\-\[])s(\d{1,2})[ ._\-]*e(\d{1,3})(?=$|[ ._\-\]])',
        r'(?i)(?:^|[ ._\-\[])(\d{1,2})x(\d{1,3})(?=$|[ ._\-\]])',
        r'(?i)season[ ._\-]*(\d{1,2}).{0,16}?episode[ ._\-]*(\d{1,3})',
        r'(?i)(\d{1,2})\s*\.\s*(?:rada|řada)\s*(\d{1,3})\s*\.\s*(?:dil|díl)',
    )
    for pattern in patterns:
        match = re.search(pattern, value)
        if not match:
            continue
        if 'rada' in pattern:
            season, episode = int(match.group(1)), int(match.group(2))
        else:
            season, episode = int(match.group(1)), int(match.group(2))
        if season < 0 or episode < 1:
            continue
        tail = value[match.end():].strip(' ._-[]()')
        tail = re.sub(r'\.(mkv|mp4|avi|m4v|mov|ts|wmv)$', '', tail, flags=re.I)
        return season, episode, tail
    return None


def audio_languages_from_filename(filename):
    """Infer explicit audio-language hints; this does not inspect media streams."""
    value = _plain(filename)
    words = set(re.sub(r'[^a-z0-9]+', ' ', value).split())
    subtitle = bool(words.intersection({'sub', 'subs', 'subtitle', 'subtitles', 'titulky'}))
    cz = any(marker in value for marker in (
        'cz dabing', 'czech dub', 'cz audio', 'czech audio',
        'cz dab', 'cesky dabing'
    )) or (bool(words.intersection({'cz', 'cze', 'czech', 'cesky'})) and not subtitle)
    en = any(marker in value for marker in (
        'english audio', 'eng audio', 'en audio', 'english dub', 'eng dub'
    )) or (bool(words.intersection({'en', 'eng', 'english'})) and not subtitle)
    return (['cz'] if cz else []) + (['en'] if en else [])


def quality_label(filename):
    value = _plain(filename)
    if re.search(r'(?<![a-z0-9])(2160p|4k|uhd)(?![a-z0-9])', value):
        return '4K UHD'
    if re.search(r'(?<![a-z0-9])1080p(?![a-z0-9])', value):
        return '1080p Full HD'
    if re.search(r'(?<![a-z0-9])720p(?![a-z0-9])', value):
        return '720p HD'
    if re.search(r'(?<![a-z0-9])(480p|576p|dvdrip|sd)(?![a-z0-9])', value):
        return 'SD'
    return 'Neurčeno'


def manual_series_files(title, episodes, audio_filter=None, poster=None):
    """Build entries only from admin-saved links; extract missing IDs from URLs and require explicit language when filtering."""
    files = []
    quality_tokens = {
        '4k uhd': '4K', 'uhd': '4K', '2160p': '4K',
        '1080p full hd': '1080p', '1080p': '1080p',
        '720p hd': '720p', '720p': '720p',
        'sd': 'SD', '480p': '480p', '576p': '576p'
    }
    for episode_data in episodes or []:
        try:
            season = int(episode_data.get('season_number'))
            episode = int(episode_data.get('episode_number'))
        except (TypeError, ValueError, AttributeError):
            continue
        episode_name = str(episode_data.get('name') or ('Epizoda %02d' % episode)).strip()
        sources = episode_data.get('sources')
        if not isinstance(sources, list) or not sources:
            legacy_url = str(episode_data.get('webshare_url') or '').strip()
            if legacy_url:
                sources = [{
                    'webshare_url': legacy_url,
                    'webshare_ident': episode_data.get('webshare_ident'),
                    'quality': 'Neurčeno',
                    'language': ''
                }]
            else:
                sources = []
        for source in sources[:2]:
            if not isinstance(source, dict):
                continue
            url = str(source.get('webshare_url') or source.get('url') or '').strip()
            ident = str(source.get('webshare_ident') or '').strip()
            if not ident:
                match = re.search(r'webshare\.cz/#/file/([A-Za-z0-9]+)', url, re.I)
                ident = match.group(1) if match else ''
            if not ident:
                continue

            language = str(source.get('language') or '').strip()
            language_normalized = _plain(language)
            language_tokens = set(re.split(r'[^a-z0-9]+', language_normalized))
            if (language_tokens.intersection({'cz', 'cze', 'czech', 'cesky', 'sk', 'slovak'})
                    or any(token.startswith(('cest', 'sloven', 'czech', 'slovak'))
                           for token in language_tokens)):
                language_code = 'cz'
                language_marker = 'CZ'
            elif language_tokens.intersection({'en', 'eng', 'english'}):
                language_code = 'en'
                language_marker = 'EN'
            elif 'multi' in language_tokens:
                language_code = 'multi'
                language_marker = 'MULTI'
            else:
                language_code = ''
                language_marker = ''

            if audio_filter and language_code != audio_filter:
                continue

            quality = str(source.get('quality') or 'Neurčeno').strip()
            quality_marker = quality_tokens.get(_plain(quality), '')
            if not quality_marker:
                quality_match = re.search(r'(2160p|1080p|720p|480p|576p|4k|uhd)', _plain(quality))
                quality_marker = quality_match.group(1).upper() if quality_match else ''
            markers = [value for value in (quality_marker, language_marker) if value]
            filename = '%s S%02dE%02d %s %s.mkv' % (
                str(title or 'Seriál').strip(), season, episode, episode_name,
                ' '.join(markers)
            )
            try:
                size = max(0, int(source.get('size') or 0))
            except (TypeError, ValueError):
                size = 0
            files.append({
                'ident': ident,
                'name': filename,
                'size': size,
                'img': poster or 'DefaultVideo.png',
                '_episode': [season, episode, episode_name],
                '_manual': True,
                '_quality': quality,
                '_language': language_code
            })
    return files



GENRE_ALIASES = {
    'action': 'Akční', 'action adventure': 'Akční a dobrodružný',
    'action & adventure': 'Akční a dobrodružný',
    'adventure': 'Dobrodružný', 'animation': 'Animovaný',
    'comedy': 'Komedie', 'crime': 'Krimi', 'documentary': 'Dokumentární',
    'drama': 'Drama', 'family': 'Rodinný', 'fantasy': 'Fantasy',
    'history': 'Historický', 'horror': 'Horor', 'music': 'Hudební',
    'mystery': 'Mysteriózní', 'romance': 'Romantický',
    'science fiction': 'Sci-fi', 'sci-fi & fantasy': 'Sci-fi a fantasy',
    'tv movie': 'Televizní film', 'thriller': 'Thriller',
    'war': 'Válečný', 'western': 'Western', 'reality': 'Reality',
    'news': 'Zpravodajství', 'talk': 'Talk show', 'soap': 'Mýdlová opera',
    'vedeckofantasticky': 'Sci-fi', 'akční': 'Akční',
    'dobrodružný': 'Dobrodružný', 'animovaný': 'Animovaný',
    'komedie': 'Komedie', 'krimi': 'Krimi', 'dokumentární': 'Dokumentární',
    'drama': 'Drama', 'rodinný': 'Rodinný', 'historický': 'Historický',
    'horor': 'Horor', 'hudební': 'Hudební', 'mysteriózní': 'Mysteriózní',
    'romantický': 'Romantický', 'thriller': 'Thriller',
    'válečný': 'Válečný', 'western': 'Western', 'fantasy': 'Fantasy',
}


def canonical_genre(value):
    key = ' '.join(_plain(value).replace('&', ' & ').split())
    return GENRE_ALIASES.get(key, str(value or '').strip())


def genres_from_entry(entry):
    values = entry.get('genres') or []
    if isinstance(values, str):
        try:
            import json
            values = json.loads(values)
        except Exception:
            values = [values]
    if not isinstance(values, (list, tuple)):
        return []
    return [canonical_genre(value) for value in values if value]
