# -*- coding: utf-8 -*-
import time, urllib.parse
import xbmc, xbmcaddon
from resources.lib import local_progress, device

ADDON = xbmcaddon.Addon()
PLUGIN_ID = 'plugin.video.websharecinema'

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
        self.identity = None
        self.last_saved = 0
        self.last_file = ''
        self.last_position = 0
        self.last_duration = 0
        self.title = ''
        self.original_title = ''
        self.year = ''

    def onAVStarted(self):
        self._start_item()

    def onPlayBackStopped(self):
        self._save(force=True)
        self._reset()

    def onPlayBackEnded(self):
        self._save(force=True, completed=True)
        self._reset()

    def _reset(self):
        self.identity = None
        self.last_file = ''
        self.title = ''
        self.original_title = ''
        self.year = ''

    def _start_item(self):
        try:
            file_path = self.getPlayingFile()
            identity = item_identity(file_path)
            tag = self.getVideoInfoTag()
            if not identity:
                try:
                    tmdb_id = tag.getUniqueID('tmdb')
                    if tmdb_id:
                        season_value = int(tag.getSeason() or 0)
                        episode_value = int(tag.getEpisode() or 0)
                        season = season_value if season_value > 0 else None
                        episode = episode_value if episode_value > 0 else None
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
            try:
                self.title = tag.getTitle() or ''
                self.year = str(tag.getYear() or '')
            except Exception:
                self.title, self.year = '', ''
            self.original_title = ''
            row = local_progress.get(*identity)
            if row:
                position = int(row.get('position_seconds') or 0)
                duration = int(row.get('duration_seconds') or 0)
                if position > 60 and (not duration or position < duration - 90):
                    import xbmcgui
                    if xbmcgui.Dialog().yesno(
                        'Filmflix',
                        'Pokračovat od %d:%02d?' % (position // 60, position % 60)
                    ):
                        self.seekTime(float(position))
        except Exception as exc:
            xbmc.log('Filmflix local progress start: %s' % exc, xbmc.LOGWARNING)

    def _save(self, force=False, completed=False):
        if not self.identity:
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
            local_progress.save(
                tmdb_id, media_type, position, duration, season, episode,
                title=self.title, original_title=self.original_title,
                year=self.year, completed=done
            )
            self.last_saved = time.time()
        except Exception as exc:
            xbmc.log('Filmflix local progress save: %s' % exc, xbmc.LOGWARNING)

def run():
    device.ping(launch=True)
    last_device_ping = time.time()
    player = ProgressPlayer()
    monitor = xbmc.Monitor()
    while not monitor.abortRequested():
        if time.time() - last_device_ping >= 1800:
            device.ping(launch=False)
            last_device_ping = time.time()
        if player.isPlaying():
            if player.identity is None:
                player._start_item()
            player._save()
        monitor.waitForAbort(10)

if __name__ == '__main__':
    run()
