# -*- coding: utf-8 -*-
import json
import os
import platform
import urllib.request
import uuid

import xbmc
import xbmcaddon
import xbmcvfs

ADDON = xbmcaddon.Addon()
BROKER_URL = 'https://hqnetgsadbtljrzkchnk.supabase.co/functions/v1/webshare-broker'


def get_device_key():
    profile = xbmcvfs.translatePath(ADDON.getAddonInfo('profile'))
    if not xbmcvfs.exists(profile):
        xbmcvfs.mkdirs(profile)
    path = os.path.join(profile, 'device_id.txt')
    try:
        handle = xbmcvfs.File(path, 'r')
        value = handle.read().strip().lower()
        handle.close()
        if len(value) == 64 and all(c in '0123456789abcdef' for c in value):
            return value
    except Exception:
        pass
    value = uuid.uuid4().hex + uuid.uuid4().hex
    try:
        handle = xbmcvfs.File(path, 'w')
        handle.write(value)
        handle.close()
    except Exception as exc:
        xbmc.log('Filmflix device id could not be saved: %s' % exc, xbmc.LOGWARNING)
    return value


def ping(launch=False):
    try:
        system = (xbmc.getInfoLabel('System.Platform') or platform.system() or 'Unknown').strip()
        info = {
            'platform': 'kodi',
            'name': ('Kodi on ' + system)[:80],
            'version': ADDON.getAddonInfo('version') or ''
        }
        payload = {
            'action': 'device_ping' if launch else 'device_heartbeat',
            'device_info': info
        }
        request = urllib.request.Request(
            BROKER_URL,
            data=json.dumps(payload).encode('utf-8'),
            headers={
                'Content-Type': 'application/json',
                'Accept': 'application/json',
                'x-filmflix-device': get_device_key()
            },
            method='POST'
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            response.read()
    except Exception as exc:
        xbmc.log('Filmflix device registration failed: %s' % exc, xbmc.LOGDEBUG)
