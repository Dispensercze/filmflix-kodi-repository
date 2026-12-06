# Filmflix Kodi Repository

Official Kodi update feed for Filmflix, targeting Kodi 21.3 Omega.

## One-ZIP installation

Install the single `Filmflix_Installer_Kodi_21.3_v0.2.4.zip` package from Kodi's **Install from zip file** menu. The Filmflix add-on includes an additional `xbmc.addon.repository` extension called **Filmflix Updates**, so Kodi registers the update feed as part of the same add-on installation. No separate repository ZIP is required.

## Feed

- `addons.xml`
- `addons.xml.md5`
- Add-on ID: `plugin.video.websharecinema`
- Current feed version: `0.2.4`

Future updates must publish a new versioned ZIP at:
`plugin.video.websharecinema/plugin.video.websharecinema-VERSION.zip`

and update `addons.xml` and `addons.xml.md5` together.

The current feed is configured, but a future package ZIP still needs to be published before Kodi can download a newer version.
