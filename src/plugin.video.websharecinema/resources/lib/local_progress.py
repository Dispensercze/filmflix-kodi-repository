# -*- coding: utf-8 -*-
"""Per-device playback progress stored in the Kodi add-on profile."""
import json
import os
import sqlite3
import xbmcaddon
import xbmcvfs

def _connection():
    profile = xbmcvfs.translatePath(xbmcaddon.Addon().getAddonInfo('profile'))
    xbmcvfs.mkdirs(profile)
    path = os.path.join(profile, 'filmflix_progress.sqlite')
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute('''CREATE TABLE IF NOT EXISTS progress (
        tmdb_id INTEGER NOT NULL,
        media_type TEXT NOT NULL,
        season_number INTEGER,
        episode_number INTEGER,
        title TEXT NOT NULL DEFAULT '',
        original_title TEXT NOT NULL DEFAULT '',
        year TEXT NOT NULL DEFAULT '',
        position_seconds INTEGER NOT NULL DEFAULT 0,
        duration_seconds INTEGER NOT NULL DEFAULT 0,
        updated_at INTEGER NOT NULL,
        PRIMARY KEY (tmdb_id, media_type, season_number, episode_number)
    )''')
    db.commit()
    return db

def get(tmdb_id, media_type, season=None, episode=None):
    db = _connection()
    try:
        row = db.execute('''SELECT * FROM progress WHERE tmdb_id=? AND media_type=?
            AND season_number IS ? AND episode_number IS ?''',
            (int(tmdb_id), media_type, int(season or 0), int(episode or 0))).fetchone()
        return dict(row) if row else None
    finally:
        db.close()

def save(tmdb_id, media_type, position, duration, season=None, episode=None,
         title='', original_title='', year='', completed=False):
    db = _connection()
    try:
        if completed:
            db.execute('''DELETE FROM progress WHERE tmdb_id=? AND media_type=?
                AND season_number IS ? AND episode_number IS ?''',
                (int(tmdb_id), media_type, int(season or 0), int(episode or 0)))
        else:
            db.execute('''INSERT INTO progress
                (tmdb_id, media_type, season_number, episode_number, title,
                 original_title, year, position_seconds, duration_seconds, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, strftime('%s','now'))
                ON CONFLICT(tmdb_id, media_type, season_number, episode_number)
                DO UPDATE SET title=excluded.title, original_title=excluded.original_title,
                 year=excluded.year, position_seconds=excluded.position_seconds,
                 duration_seconds=excluded.duration_seconds, updated_at=excluded.updated_at''',
                (int(tmdb_id), media_type, int(season or 0), int(episode or 0), title or '', original_title or '',
                 str(year or ''), max(0, int(position)), max(0, int(duration or 0))))
        db.commit()
    finally:
        db.close()

def list_all():
    db = _connection()
    try:
        rows = db.execute('SELECT * FROM progress ORDER BY updated_at DESC').fetchall()
        \n        result = [dict(row) for row in rows]\n        for row in result:\n            row['season_number'] = row['season_number'] or None\n            row['episode_number'] = row['episode_number'] or None\n        return result
    finally:
        db.close()

def delete(tmdb_id, media_type, season=None, episode=None):
    db = _connection()
    try:
        db.execute('''DELETE FROM progress WHERE tmdb_id=? AND media_type=?
            AND season_number IS ? AND episode_number IS ?''',
            (int(tmdb_id), media_type, season, episode))
        db.commit()
    finally:
        db.close()
