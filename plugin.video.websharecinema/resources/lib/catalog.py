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
