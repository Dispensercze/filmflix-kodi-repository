# -*- coding: utf-8 -*-
import time, urllib.parse
import xbmc, xbmcaddon
from resources.lib.supabase import Supabase

ADDON = xbmcaddon.Addon()
PLUGIN_ID = 'plugin.video.websharecinema'

def cloud():
    email = ADDON.getSetting('cloud_email').strip()
    password = ADDON.getSetting('cloud_password')
    if not email or not password:
        return None
    api = Supabase(email, password)
    api.sign_in()
    return api

def item_identity(file_path):
    try:
        parsed = urllib.parse.urlparse(file_path)
        if parsed.scheme != 'plugin' or parsed.netloc != PLUGIN_ID:
            return None
        q = dict(urllib.parse.parse_qsl(parsed.query))
        if q.get('mode') != 'play' or not q.get('tmdb_id'):
            return None
        kind = q.get('kind') or 'movie'
        season = int(q['season']) if q.get('season', '').isdigit() else None
        episode = int(q['episode']) if q.get('episode', '').isdigit() else None
        return (int(q['tmdb_id']), kind, season, episode)
    except Exception:
        return None

class ProgressPlayer(xbmc.Player):
    def __init__(self):
        xbmc.Player.__init__(self)
        self.api = None
        self.identity = None
        self.last_saved = 0
        self.resume_checked = False
        self.last_file = ''
        self.last_position = 0
        self.last_duration = 0

    def onAVStarted(self):
        self._start_item()

    def onPlayBackStopped(self):
        self._save(force=True)
        self.identity = None
        self.last_file = ''

    def onPlayBackEnded(self):
        self._save(force=True, completed=True)
        self.identity = None
        self.last_file = ''

    def _start_item(self):
        try:
            file_path = self.getPlayingFile()
            identity = item_identity(file_path)
            if not identity:
                try:
                    tag = self.getVideoInfoTag()
                    tmdb_id = tag.getUniqueID('tmdb')
                    if tmdb_id:
                        season = int(tag.getSeason()) if int(tag.getSeason() or 0) > 0 else None
                        episode = int(tag.getEpisode()) if int(tag.getEpisode() or 0) > 0 else None
                        media_type = 'tv' if season is not None or episode is not None else 'movie'
                        identity = (int(tmdb_id), media_type, season, episode)
                except Exception:
                    identity = None
            if not identity:
                return
            self.identity = identity
            self.last_file = file_path
            self.last_saved = 0
            self.last_position = 0
            self.last_duration = 0
            self.resume_checked = False
            if self.api is None:
                self.api = cloud()
            if self.api:
                row = self.api.get_progress(*identity)
                if row and not row.get('completed'):
                    position = int(float(row.get('position_seconds') or 0))
                    duration = int(float(row.get('duration_seconds') or 0))
                    if position > 60 and (not duration or position < duration - 90):
                        self.resume_checked = True
                        if xbmcgui_yesno('Pokračovat v přehrávání?', 'Pokračovat od %d:%02d?' % (position // 60, position % 60)):
                            self.seekTime(float(position))
        except Exception as exc:
            xbmc.log('Filmflix progress start: %s' % exc, xbmc.LOGWARNING)

    def _save(self, force=False, completed=False):
        if not self.identity or self.api is None:
            return
        try:
            if self.isPlaying():
                self.last_position = int(self.getTime())
                self.last_duration = int(self.getTotalTime())
            position = self.last_position
            duration = self.last_duration
            if position < 20 and not completed:
                return
            if not force and time.time() - self.last_saved < 15:
                return
            done = completed or (duration > 0 and position >= duration - max(90, int(duration * 0.08)))
            tmdb_id, media_type, season, episode = self.identity
            self.api.save_progress(tmdb_id, media_type, position, duration, season, episode, done)
            self.last_saved = time.time()
        except Exception as exc:
            xbmc.log('Filmflix progress save: %s' % exc, xbmc.LOGWARNING)

def run():
    player = ProgressPlayer()
    monitor = xbmc.Monitor()
    while not monitor.abortRequested():
        if player.isPlaying():
            if player.identity is None:
                player._start_item()
            player._save()
        monitor.waitForAbort(10)

def xbmcgui_yesno(heading, message):
    import xbmcgui
    return xbmcgui.Dialog().yesno(heading, message)

if __name__ == '__main__':
    run()
