# Caption Studio — Free Subtitle to Text+ Plugin for DaVinci Resolve Studio

A free, open-source, zero-dependency Python Workflow Integration plugin for **DaVinci Resolve Studio** that reads a native subtitle track, lets you edit, split, merge, segment, and wrap captions in a built-in UI, and converts them to styled **and animated** **Text+ / Fusion Title** clips on a new video track — without duplicating your timeline.

> **Build:** `2026.12.27.1` · **Dependencies:** Python standard library only · **License:** MIT · **UI language:** Hungarian

---

## Important Requirements

- **DaVinci Resolve Studio is required.** `Workspace → Workflow Integrations` is a Studio-only feature in DaVinci Resolve; it does **not** run in DaVinci Resolve Free.
- Live-tested on **macOS** with **DaVinci Resolve Studio 21.1.1**. Cross-platform data/log paths for Windows and Linux are implemented and unit-tested, but not yet live-tested inside Resolve on Windows/Linux.
- No third-party `.drb` template packs (such as Snap Captions) are bundled. Instead, Caption Studio ships with **24 original built-in Text+ style presets (10 static + 14 animated)** that apply cleanly to any standard Resolve `Text+` template you drag into your Media Pool.

## Built-In Text+ Style Presets (24 total)

All presets use pure Fusion `Text+` scalar parameters (fill, outline, drop shadow, size, spacing) and — for animated styles — **FPS-independent, clip-length-adaptive Fusion SimpleExpressions** (`time`, `comp.RenderStart`, `comp.RenderEnd`). Position-based animations read and preserve your template's `Center` coordinate. They carry **zero external font dependencies** and respect your template's font unless you enable the manual Font override.

### Static Styles (10)

| Preset | Fill | Outline | Shadow | Size | Best for |
| --- | --- | --- | --- | --- | --- |
| **Clean White** | `#FFFFFF` | `#000000` | Soft | `0.065` | General videos |
| **Bold Yellow** | `#FFE135` | `#000000` (thick) | Soft | `0.075` | Reels / Shorts |
| **Light Blue** | `#ADD8E6` | `#0E1726` | Soft | `0.068` | Clean accent captions |
| **Neon Mint** | `#4FFFB0` | `#0A1412` | Soft | `0.070` | Modern / dynamic edits |
| **Warm Coral** | `#FF7A59` | `#1A0F0C` | Soft | `0.070` | Friendly creator videos |
| **Cinema Cream** | `#F4EFE6` | None | Soft (wide) | `0.052` | Cinematic / narrative |
| **Minimal White** | `#FFFFFF` | None | Soft | `0.056` | Minimalist edits |
| **Punchy Red Accent** | `#FF3B30` | `#FFFFFF` | Soft | `0.074` | High-impact callouts |
| **Soft Lavender** | `#C8B6FF` | `#1B1530` | Soft | `0.068` | Calm / aesthetic edits |
| **Gold Documentary** | `#F5C542` | `#161208` | Soft | `0.062` | Documentaries & interviews |

### Animated Styles (14)

| Preset | Animation | Color | Effect |
| --- | --- | --- | --- |
| **⚡ Pop In • White** | `pop` | `#FFFFFF` | Snappy scale overshoot (`0.72× → ~1.09× → 1.00×`) + fade-in |
| **⚡ Pop In Bold • Yellow** | `pop` | `#FFE135` | Punchy Reels/Shorts yellow pop-in with thick black outline |
| **⚡ Kinetic Bounce • Mint** | `bounce` | `#4FFFB0` | Elastic scale pop + gentle vertical bounce |
| **⚡ Smooth Fade • White** | `fade` | `#FFFFFF` | Synchronized fade-in & fade-out across fill, outline, and shadow |
| **⚡ Typewriter • White** | `typewriter` | `#FFFFFF` | Progressive Write On (`End` 0→1 across first 75% of clip) |
| **⚡ Typewriter • Yellow** | `typewriter` | `#FFE135` | High-contrast yellow typewriter reveal |
| **⚡ Slide Up • White** | `slide_up` | `#FFFFFF` | Smooth ease-out rise from below baseline + fade-in |
| **⚡ Slide Up • Coral** | `slide_up` | `#FF7A59` | Energetic coral rise + fade-in |
| **⚡ Slide Down • Light Blue** | `slide_down` | `#ADD8E6` | Clean ease-out drop from above baseline + fade-in |
| **⚡ Focus Pull • White** | `focus_pull` | `#FFFFFF` | Cinematic blur-to-sharp reveal (`SoftnessX1/Y1` `12 → 0`) + fade-in |
| **⚡ Tracking Expand • Cream** | `tracking` | `#F4EFE6` | Subtle letter-spacing expand + fade-in |
| **⚡ Subtle Zoom • Gold** | `zoom` | `#F5C542` | Slow push-in (`0.94× → 1.03×` over clip) + fade-in/out |
| **⚡ Tilt Pop • Red** | `tilt_pop` | `#FF3B30` | Scale pop + playful angle settle (`-4.5° → 0°`) |
| **⚡ Floating Wiggle • Lavender** | `float_wiggle` | `#C8B6FF` | Soft pop-in followed by subtle continuous float & sway |

You can customize or add presets by copying [`presets.json`](./presets.json) into your Caption Studio data folder (and editing the JSON array):
- **macOS:** `~/Library/Application Support/Caption Studio/presets.json`
- **Windows:** `%APPDATA%\Caption Studio\presets.json`
- **Linux:** `~/.local/share/caption-studio/presets.json`

> **Note:** The 24 preset definitions, all Fusion animation expressions (evaluated mathematically across 24–60 fps and 1–90 frame clips), and cross-platform path helpers are verified by automated unit tests. They have **not** yet been live-rendered inside DaVinci Resolve Studio on a timeline — always test with the default **"Próba: csak az első felirat"** (single-caption trial) checkbox first.

## Installation

Copy `CaptionStudio.py` into your DaVinci Resolve **Workflow Integration Plugins** folder, then restart Resolve:

- **macOS:**
  ```text
  /Library/Application Support/Blackmagic Design/DaVinci Resolve/Workflow Integration Plugins/
  ```
- **Windows:**
  ```text
  %PROGRAMDATA%\Blackmagic Design\DaVinci Resolve\Support\Workflow Integration Plugins\
  ```
- **Linux:**
  ```text
  /opt/resolve/Workflow Integration Plugins/
  ```

### Quick Start (no third-party packs needed)

1. In DaVinci Resolve Studio, drop a standard **Text+** title from **Effects → Titles → Text+** onto your timeline, style/position it however you like (make sure it is at least as long as your longest subtitle), and drag it into a **Media Pool** folder.
2. Select that Media Pool folder.
3. Open **Workspace → Workflow Integrations → CaptionStudio**.
4. Read your subtitle track, optionally edit/split/merge/wrap the captions.
5. Select your **Text+** template from the top dropdown, then pick any of the **24 built-in presets** (static or `⚡` animated).
6. Keep **"Próba: csak az első felirat"** checked for your first test and click **Feliratok elkészítése az EREDETI idővonal új sávján**.

## Features

- Read captions directly from any subtitle track on the active timeline.
- Edit caption text, insert line breaks, **split**, **merge**, **delete**, and **undo** (up to 50 steps).
- Automatic **re-segmentation** (max characters / max words) and **line wrapping**.
- Save/open caption edits as JSON plus one-click **quick save/load** per timeline and subtitle track.
- **24 built-in Text+ presets (10 static + 14 animated via Fusion SimpleExpressions)** plus optional local `.drb` template pack discovery (`DATA_DIR/Templates/` or `~/Downloads/Snap-Captions-*/...`).
- Optional **Font / Style / Size** and **HEX fill color** overrides (`#RRGGBB`, with readback verification and a quick `#ADD8E6` light-blue button).
- Handles mismatched template/timeline FPS with floor rounding (never overrunning the source caption).
- Safe **rollback** of created clips/tracks on error or cancellation, and refuses to start while rendering is in progress.

## Running Tests

No Resolve instance is needed for the automated unit tests:

```bash
python3 -B -m unittest discover -s . -v
```

*(If no local Snap Captions `.drb` pack is installed, `test_local_previews_do_not_call_resolve` skips itself cleanly.)*

---

## Magyar útmutató

A **Caption Studio** egy ingyenes, nyílt forráskódú (MIT licencű), külső könyvtárakat nem igénylő **DaVinci Resolve Studio** Workflow Integration bővítmény, amely a Resolve saját feliratsávját beolvassa, szerkeszthetővé és újratagolhatóvá teszi, majd stílusozott és **animált Text+ / Fusion Title** klipekként egy új videósávra helyezi az eredeti idővonalon.

### Fontos feltételek

- **DaVinci Resolve Studio szükséges:** a `Workspace → Workflow Integrations` funkció az ingyenes (Free) verzióban nem elérhető.
- Élőben tesztelve: **macOS + DaVinci Resolve Studio 21.1.1**. A Windows/Linux útvonalak, a 24 beépített preset és az animációs Fusion-kifejezések automatikus egységtesztekkel ellenőrizve vannak, de éles Resolve idővonalon még nincsenek végigpróbálva — első használatnál hagyd bekapcsolva a **Próba: csak az első felirat** pipát.
- A repó **nem tartalmaz** külső gyártójú `.drb` sablonokat (pl. Snap Captions). Helyettük **24 saját, beépített Text+ preset (10 statikus + 14 animált)** érhető el, amelyek bármilyen saját Media Pool-os **Text+** sablonra alkalmazhatók.

### Használat lépésről lépésre

1. Másold a `CaptionStudio.py` fájlt a Resolve `Workflow Integration Plugins` mappájába (útvonalak fentebb), majd indítsd újra a DaVinci Resolve Studio-t.
2. Húzz egy egyszerű **Text+** címet a Media Pool egy mappájába (legalább olyan hosszú legyen, mint a leghosszabb felirat), és válaszd ki azt a mappát.
3. Indítsd el a bővítményt: **Workspace → Workflow Integrations → CaptionStudio**.
4. Állítsd be a feliratsáv számát, és kattints a **Beolvasás az aktív idővonalról** gombra.
5. Szerkeszd a szöveget (**Szöveg alkalmazása**), szükség esetén használd a **Kettévágás**, **Összevonás a következővel**, **Törlés**, **Feliratok újratagolása**, **Sortördelés** és **Visszavonás** gombokat.
6. A felső listából válaszd ki a Media Pool **Text+** sablont, alatta pedig a **Beépített Text+ stílus preset** legördülőből bármelyik statikus vagy `⚡` animált stílust. *(A `presets.json` az adatkönyvtárba másolva szabadon bővíthető.)*
7. Opcionálisan felülírhatod a betűtípust, betűméretet és a HEX kitöltésszínt is (`#RRGGBB`).
8. **Feliratok elkészítése az EREDETI idővonal új sávján** — teljes futáskor a forrásfeliratsáv elrejtésre kerül (nem törlődik), hiba vagy megszakítás esetén pedig az új klipek és az üres sáv visszavonásra kerülnek.

### Egyéb tudnivalók

- Eltérő sablon- és idővonal-fps esetén a végpont a sablon képkockájára lefelé kerekedik (túlnyúlás nincs).
- A **karaoke** stílusok szavankénti kiemelése nem igazodik automatikusan a beszédhez, mert a natív feliratsáv nem ad szóidőzítést.
- A két ismert, ellenőrzésen elbukó külső sablon (`SC-52-Random Angle Pop`, `SC-6-Fire`) ki van szűrve a listából.
- A `SC-69-Focus Pull` sablon alapértelmezés szerint `Anton` / `Regular` betűtípust használ, ha nincs kézi felülírás.
- A gyorsmentések és API-naplók (`logs/api.jsonl`) operációs rendszerhez igazodó mappába kerülnek (`DATA_DIR`).
- Egy elakadt natív Resolve API-hívást a Python nem tud megszakítani.

## License

Released under the [MIT License](./LICENSE).
