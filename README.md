# Filmflix Kodi Repository

Oficiální aktualizační zdroj doplňku **Filmflix 2.2.0** pro Kodi 21.3 Omega.

## Aktuální vydání: 2.2.0

- **Novinky:** pouze tituly s datem vydání v posledních třech kalendářních měsících.
- **Ručně spravované seriály:** zobrazují pouze uložené epizody a odkazy. Pokud se nepodaří ověřit katalogový záznam, doplněk nespustí široké vyhledávání, které by mohlo přimíchat cizí soubory.
- **Automatické vyhledávání seriálů:** omezeno na jednu stránku výsledků pro název a originální název; soubory musí splnit přísnější shodu názvu.
- **Výběr kvality:** zachovává volbu kvality a limit pěti souborů v jedné kvalitě.
- **Webshare:** časový limit API zvýšený na 45 sekund a samostatná diagnostika přihlášení a ověření relace.

Katalog filmů a seriálů používá sdílená metadata; přehrávání zůstává osobní přes Webshare.

## Instalace

Nejprve nainstaluj ZIP repozitáře `repository.filmflix/repository.filmflix-1.0.4.zip` přes **Doplňky → Instalovat ze ZIP souboru**. Potom nainstaluj nebo aktualizuj doplněk Filmflix z nabídky **Doplňky → Instalovat z repozitáře → Filmflix Repository**.

Repozitář a samotný doplněk jsou oddělené balíčky. Aktualizační metadata jsou v souborech `addons.xml` a `addons.xml.md5`.

## Identifikace

- ID doplňku: `plugin.video.websharecinema`
- Aktuální verze Filmflix: `2.2.0`
- ID repozitáře: `repository.filmflix`
- Verze repozitáře: `1.0.4`

Balíčky a aktualizační metadata se vytvářejí automaticky po změně zdrojových souborů ve složce `src/` nebo build skriptu.
