# -*- coding: utf-8 -*-
import sys, os, json, urllib.parse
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
    username = ADDON.getSetting('username').strip()
    password = ADDON.getSetting('password')
    if not username or not password:
        xbmcgui.Dialog().ok('Filmflix', 'Nejdříve nastav svůj Webshare účet v Nastavení doplňku.')
        ADDON.openSettings()
        return None
    api = Webshare(username, password, ADDON.getSettingBool('keep_logged_in'), ADDON.getSettingBool('force_https'))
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
    folder('Filmy', 'catalog', kind='movie')
    folder('Seriály', 'catalog', kind='tv')
    folder('Aktualizovat společný katalog', 'sync_catalog')
    folder('Vyhledávání ve společné knihovně', 'tmdb_search')
    folder('Vyhledat soubor ve Webshare', 'ws_search')
    folder('Registrace Filmflix účtu', 'register')
    folder('Oblíbené', 'favorites')
    folder('Moje historie', 'history')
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

def show_catalog(media_type=None, search=None):
    try:
        api = cloud(False)
        if api:
            items = api.catalog(media_type, 100)
        else:
            items = Supabase().catalog(media_type, 100)
        if search:
            needle = search.casefold()
            items = [x for x in items if needle in (x.get('title') or '').casefold()]
        for movie in items:
            title = movie.get('title') or 'Bez názvu'
            year = (movie.get('release_date') or '')[:4]
            label = '%s (%s)' % (title, year) if year else title
            li = xbmcgui.ListItem(label=label)
            li.setInfo('video', {'title': title, 'plot': movie.get('overview') or '', 'year': int(year) if year.isdigit() else 0,
                'mediatype': 'movie' if movie.get('media_type') == 'movie' else 'tvshow',
                'genre': movie.get('genres') or [], 'rating': movie.get('vote_average') or 0})
            poster = movie.get('poster_path')
            art = 'https://image.tmdb.org/t/p/w500' + poster if poster else 'DefaultVideo.png'
            li.setArt({'thumb': art, 'poster': art, 'fanart': 'https://image.tmdb.org/t/p/w1280' + movie['backdrop_path'] if movie.get('backdrop_path') else art})
            li.addContextMenuItems([('Přidat do oblíbených', 'RunPlugin(%s)' % url_for(mode='add_fav', tmdb_id=movie['tmdb_id'], kind=movie['media_type']))])
            li.setProperty('IsPlayable', 'false')
            xbmcplugin.addDirectoryItem(HANDLE, url_for(mode='availability', tmdb_id=movie['tmdb_id'], kind=movie['media_type'], title=title, year=year), li, True)
        xbmcplugin.endOfDirectory(HANDLE)
    except Exception as exc:
        xbmcgui.Dialog().ok('Filmflix', 'Katalog: %s' % exc)
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)

def availability(title, year='', tmdb_id='', media_type='movie'):
    query = title + (' ' + year if year else '')
    try:
        api = webshare()
        if not api: return xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
        results = api.search(query, 0, max(10, min(100, int(ADDON.getSetting('page_size') or '30'))), 'recent')
        if not results:
            xbmcgui.Dialog().ok('Filmflix', 'V tomto Webshare účtu nebyl nalezen odpovídající soubor.')
        for f in results:
            name = f['name']
            li = xbmcgui.ListItem(label='%s  [COLOR grey]%s[/COLOR]' % (name, human_size(f['size'])))
            li.setInfo('video', {'title': name, 'mediatype': 'video'})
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
        if tmdb_id:
            try:
                cloud_api = cloud(False)
                if cloud_api: cloud_api.add_history(tmdb_id, media_type)
            except Exception:
                pass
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
    elif mode == 'catalog': show_catalog(p.get('kind'))
    elif mode == 'sync_catalog':
        try:
            api = cloud(True)
            if api:
                result = api.sync_catalog(2)
                if result.get('error'): raise SupabaseError(result['error'])
                notify('Katalog aktualizován: %s položek' % result.get('upserted', 0))
        except Exception as exc:
            xbmcgui.Dialog().ok('Filmflix', 'Aktualizace katalogu: %s' % exc)
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
    elif mode == 'tmdb_search': tmdb_search(p.get('kind'))
    elif mode == 'ws_search': direct_search()
    elif mode == 'availability': availability(p.get('title', 'Video'), p.get('year', ''), p.get('tmdb_id', ''), p.get('kind', 'movie'))
    elif mode == 'play': play(p.get('ident', ''), p.get('name', 'Video'), p.get('tmdb_id', ''), p.get('kind', 'movie'))
    elif mode == 'register':
        try:
            api = Supabase(ADDON.getSetting('cloud_email').strip(), ADDON.getSetting('cloud_password'))
            if not api.email or not api.password:
                xbmcgui.Dialog().ok('Registrace', 'Nejdříve v nastavení doplň e-mail a heslo cloudového účtu.')
                ADDON.openSettings()
            else:
                result = api.sign_up()
                if result.get('access_token'):
                    notify('Cloudový účet byl vytvořen a přihlášení proběhlo.')
                else:
                    xbmcgui.Dialog().ok('Registrace', 'Požadavek byl odeslán. Pokud má projekt zapnuté potvrzení e-mailu, otevři e-mail a potvrď registraci. Pak se vrať do doplňku.')
        except Exception as exc:
            xbmcgui.Dialog().ok('Registrace', str(exc))
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
    elif mode == 'favorites': favorites()
    elif mode == 'history': history()
    elif mode == 'add_fav':
        try:
            api = cloud(True)
            if api: api.add_favorite(p.get('tmdb_id'), p.get('kind', 'movie')); notify('Přidáno do oblíbených.')
        except Exception as exc: xbmcgui.Dialog().ok('Filmflix', str(exc))
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
    elif mode == 'remove_fav':
        try:
            api = cloud(True)
            if api: api.remove_favorite(p.get('tmdb_id'), p.get('kind', 'movie')); notify('Odebráno z oblíbených.')
        except Exception as exc: xbmcgui.Dialog().ok('Filmflix', str(exc))
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
    elif mode == 'settings': ADDON.openSettings(); xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
    else: home()

if __name__ == '__main__': main()
