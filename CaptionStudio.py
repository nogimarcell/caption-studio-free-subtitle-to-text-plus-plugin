"""Caption Studio — Free Subtitle to Text+ Plugin for DaVinci Resolve Studio.
Python standard library only.
Source of API contracts: Resolve 21.1 installed Developer documentation.
"""
import copy
import html
import time
import os
import math
import json
import textwrap
import traceback
import sys
import types
import uuid
from datetime import datetime
from pathlib import Path


BUILD = '2026.12.27.1'


def default_data_dir():
    """Return an OS-appropriate user data directory for Caption Studio."""
    if sys.platform == 'win32':
        base = os.environ.get('APPDATA')
        return (Path(base) if base else Path.home() / 'AppData' / 'Roaming') / 'Caption Studio'
    if sys.platform == 'darwin':
        return Path.home() / 'Library' / 'Application Support' / 'Caption Studio'
    xdg = os.environ.get('XDG_DATA_HOME')
    return (Path(xdg) if xdg else Path.home() / '.local' / 'share') / 'caption-studio'


DATA_DIR = default_data_dir()
LOG_DIR = DATA_DIR / 'logs'


def _rgb(hex_color):
    value = hex_color.strip().lstrip('#')
    return [int(value[i:i+2], 16) / 255 for i in (0, 2, 4)]


def _make_preset(name, description, size=0.068, fill='#FFFFFF', outline=None,
                 outline_thickness=0.045, shadow=None, shadow_opacity=0.6,
                 shadow_softness=4.0, char_spacing=None, line_spacing=None,
                 animation=None):
    fr, fg, fb = _rgb(fill)
    params = {'Size': size, 'Red1': fr, 'Green1': fg, 'Blue1': fb}
    if outline is not None:
        or_, og, ob = _rgb(outline)
        params.update(Enabled2=1, Red2=or_, Green2=og, Blue2=ob, Thickness2=outline_thickness)
    else:
        params['Enabled2'] = 0
    if shadow is not None:
        sr, sg, sb = _rgb(shadow)
        params.update(Enabled3=1, Red3=sr, Green3=sg, Blue3=sb,
                      Opacity3=shadow_opacity, SoftnessX3=shadow_softness, SoftnessY3=shadow_softness)
    else:
        params['Enabled3'] = 0
    if char_spacing is not None:
        params['CharacterSpacing'] = char_spacing
    if line_spacing is not None:
        params['LineSpacing'] = line_spacing
    preset = {
        'name': name,
        'description': description,
        'fill': fill.upper(),
        'outline': outline.upper() if outline else None,
        'shadow': shadow.upper() if shadow else None,
        'animation': animation,
        'params': params,
    }
    return preset


ANIMATION_LABELS = {
    'pop': 'Pop In (overshoot)',
    'bounce': 'Kinetic Bounce',
    'fade': 'Smooth Fade In/Out',
    'typewriter': 'Typewriter (Write On)',
    'slide_up': 'Slide Up + Fade',
    'slide_down': 'Slide Down + Fade',
    'focus_pull': 'Focus Pull (blur → éles)',
    'tracking': 'Tracking Expand',
    'zoom': 'Subtle Zoom Push-In',
    'tilt_pop': 'Tilt Pop (elforgatás)',
    'float_wiggle': 'Floating Wiggle',
}


def build_animation_expressions(animation, timeline_fps=30.0, base_size=0.068,
                                base_center=(0.5, 0.5), has_outline=False,
                                has_shadow=False, base_shadow_opacity=0.6,
                                base_char_spacing=1.0):
    """Build FPS-independent, clip-length-adaptive Fusion SimpleExpressions.

    All expressions use Fusion's built-in Lua-like syntax (`time`,
    `comp.RenderStart`, `comp.RenderEnd`, `min`, `max`, `sin`, `Point`, `iif`).
    """
    if not animation:
        return {}
    if animation not in ANIMATION_LABELS:
        raise ValueError('Ismeretlen animációtípus: ' + str(animation))
    fps = float(timeline_fps) if math.isfinite(float(timeline_fps)) and float(timeline_fps) > 0 else 30.0
    s = f'{float(base_size):.6f}'
    bx, by = f'{float(base_center[0]):.6f}', f'{float(base_center[1]):.6f}'
    bso = f'{float(base_shadow_opacity):.6f}'
    bcs = f'{float(base_char_spacing):.6f}'
    # Elapsed frame relative to clip start, and safe clip duration (>= 1 frame).
    t = '(time - comp.RenderStart)'
    dur = 'max(1, comp.RenderEnd - comp.RenderStart)'
    # Normalized progress over an entry duration (clamped 0..1).
    def entry(seconds):
        frames = max(2, round(fps * seconds))
        return f'max(0, min(1, {t} / max(1, min({dur}, {frames}))))'

    def fade_expr(in_sec=0.18, out_sec=0.18, scale=1.0):
        fi = max(1, round(fps * in_sec))
        fo = max(1, round(fps * out_sec))
        half = f'max(1, ({dur}) * 0.5)'
        fin = f'min(1, {t} / min({fi}, {half}))'
        fout = f'min(1, (comp.RenderEnd - time) / min({fo}, {half}))'
        base = f'max(0, min({fin}, {fout}))'
        return base if scale == 1.0 else f'({base}) * {scale:.6f}'

    def add_opacity(exprs, in_sec=0.18, out_sec=None):
        if out_sec is None:
            p = entry(in_sec)
            exprs['Opacity1'] = p
            if has_outline:
                exprs['Opacity2'] = p
            if has_shadow:
                exprs['Opacity3'] = f'({p}) * {bso}'
        else:
            exprs['Opacity1'] = fade_expr(in_sec, out_sec, 1.0)
            if has_outline:
                exprs['Opacity2'] = fade_expr(in_sec, out_sec, 1.0)
            if has_shadow:
                exprs['Opacity3'] = fade_expr(in_sec, out_sec, float(base_shadow_opacity))

    exprs = {}
    if animation == 'pop':
        # Ease-out scale overshoot: 0.72 -> ~1.09 -> 1.00
        p = entry(0.24)
        exprs['Size'] = f'{s} * (1 + (0.09 * sin({p} * 3.14159265) - 0.28 * (1 - {p}) * (1 - {p})))'
        add_opacity(exprs, in_sec=0.10)
    elif animation == 'bounce':
        p = entry(0.32)
        exprs['Size'] = f'{s} * (1 + (0.12 * sin({p} * 3.14159265) - 0.22 * (1 - {p}) * (1 - {p})))'
        exprs['Center'] = f'Point({bx}, {by} - 0.025 * (1 - {p}) * (1 - {p}) + 0.012 * sin({p} * 3.14159265))'
        add_opacity(exprs, in_sec=0.12)
    elif animation == 'fade':
        add_opacity(exprs, in_sec=0.22, out_sec=0.22)
    elif animation == 'typewriter':
        # Reveal across first 75% of the clip so the viewer can read the full text.
        exprs['End'] = f'max(0, min(1, {t} / max(1, ({dur}) * 0.75)))'
    elif animation == 'slide_up':
        p = entry(0.26)
        exprs['Center'] = f'Point({bx}, {by} - 0.045 * (1 - {p}) * (1 - {p}) * (1 - {p}))'
        add_opacity(exprs, in_sec=0.20)
    elif animation == 'slide_down':
        p = entry(0.26)
        exprs['Center'] = f'Point({bx}, {by} + 0.045 * (1 - {p}) * (1 - {p}) * (1 - {p}))'
        add_opacity(exprs, in_sec=0.20)
    elif animation == 'focus_pull':
        p = entry(0.30)
        blur = f'12.0 * (1 - {p}) * (1 - {p})'
        exprs['SoftnessX1'] = blur
        exprs['SoftnessY1'] = blur
        add_opacity(exprs, in_sec=0.20)
    elif animation == 'tracking':
        p = entry(0.45)
        exprs['CharacterSpacing'] = f'({bcs} - 0.10) + 0.14 * (1 - (1 - {p}) * (1 - {p}))'
        add_opacity(exprs, in_sec=0.24)
    elif animation == 'zoom':
        p = f'max(0, min(1, {t} / {dur}))'
        exprs['Size'] = f'{s} * (0.94 + 0.09 * {p})'
        add_opacity(exprs, in_sec=0.18, out_sec=0.18)
    elif animation == 'tilt_pop':
        p = entry(0.26)
        exprs['Size'] = f'{s} * (1 + (0.08 * sin({p} * 3.14159265) - 0.25 * (1 - {p}) * (1 - {p})))'
        exprs['AngleZ'] = f'-4.5 * (1 - {p}) * (1 - {p})'
        add_opacity(exprs, in_sec=0.10)
    elif animation == 'float_wiggle':
        p = entry(0.22)
        speed = f'{(2.0 * math.pi / fps):.6f}'
        exprs['Size'] = f'{s} * (1 + (0.06 * sin({p} * 3.14159265) - 0.20 * (1 - {p}) * (1 - {p})))'
        exprs['Center'] = f'Point({bx} + 0.002 * sin({t} * {speed} * 0.9), {by} + 0.006 * sin({t} * {speed} * 0.6))'
        exprs['AngleZ'] = f'1.2 * sin({t} * {speed} * 0.7)'
        add_opacity(exprs, in_sec=0.12)
    return exprs


def read_center(node):
    """Read a Text+ Center input safely, falling back to (0.5, 0.5)."""
    try:
        raw = api_call('fusion.center.read', node.GetInput, 'Center')
    except Exception:
        return (0.5, 0.5)
    if isinstance(raw, dict):
        x, y = raw.get(1, raw.get('X', 0.5)), raw.get(2, raw.get('Y', 0.5))
    elif isinstance(raw, (list, tuple)) and len(raw) >= 2:
        x, y = raw[0], raw[1]
    else:
        return (0.5, 0.5)
    try:
        x, y = float(x), float(y)
    except (TypeError, ValueError):
        return (0.5, 0.5)
    if not (math.isfinite(x) and math.isfinite(y)):
        return (0.5, 0.5)
    return (x, y)


def apply_expression(node, field, expr):
    """Attach a Fusion SimpleExpression to a Text+ input."""
    inp = getattr(node, field, None)
    if inp is None or not hasattr(inp, 'SetExpression'):
        raise RuntimeError('A sablon nem támogatja az animációs mezőt: ' + field)
    if api_call('fusion.anim.expr', inp.SetExpression, expr) is False:
        raise RuntimeError('Nem sikerült beállítani az animációt: ' + field)


BUILTIN_PRESETS = [
    {
        'name': 'Sablon alapértelmezett (nincs felülírás)',
        'description': 'A választott Text+ / Fusion Title sablon eredeti megjelenése marad meg.',
        'fill': None,
        'outline': None,
        'shadow': None,
        'animation': None,
        'params': {},
    },
    # --- Static styles (10) ---
    _make_preset(
        'Clean White',
        'Tiszta fehér szöveg finom sötét körvonallal és lágy árnyékkal — általános videókhoz.',
        size=0.065, fill='#FFFFFF', outline='#000000', outline_thickness=0.04,
        shadow='#000000', shadow_opacity=0.6, shadow_softness=4.0,
    ),
    _make_preset(
        'Bold Yellow',
        'Klasszikus, kontrasztos sárga felirat vastag fekete körvonallal — Reels / Shorts videókhoz.',
        size=0.075, fill='#FFE135', outline='#000000', outline_thickness=0.07,
        shadow='#000000', shadow_opacity=0.55, shadow_softness=3.0,
    ),
    _make_preset(
        'Light Blue',
        'Halványkék kitöltés sötét körvonallal és lágy árnyékkal.',
        size=0.068, fill='#ADD8E6', outline='#0E1726', outline_thickness=0.05,
        shadow='#000000', shadow_opacity=0.6, shadow_softness=4.0,
    ),
    _make_preset(
        'Neon Mint',
        'Élénk mentazöld kiemelés sötét körvonallal — dinamikus, modern tartalmakhoz.',
        size=0.070, fill='#4FFFB0', outline='#0A1412', outline_thickness=0.05,
        shadow='#000000', shadow_opacity=0.6, shadow_softness=4.5,
    ),
    _make_preset(
        'Warm Coral',
        'Meleg korall/barack szín sötét körvonallal és lágy árnyékkal.',
        size=0.070, fill='#FF7A59', outline='#1A0F0C', outline_thickness=0.05,
        shadow='#000000', shadow_opacity=0.6, shadow_softness=4.0,
    ),
    _make_preset(
        'Cinema Cream',
        'Visszafogott, krémszínű filmes felirat körvonal nélkül, finom árnyékkal.',
        size=0.052, fill='#F4EFE6', outline=None,
        shadow='#000000', shadow_opacity=0.75, shadow_softness=6.0, line_spacing=1.1,
    ),
    _make_preset(
        'Minimal White',
        'Letisztult fehér felirat körvonal nélkül, enyhén levegős betűközzel.',
        size=0.056, fill='#FFFFFF', outline=None,
        shadow='#000000', shadow_opacity=0.55, shadow_softness=5.0, char_spacing=1.02,
    ),
    _make_preset(
        'Punchy Red Accent',
        'Erős piros kiemelés éles fehér körvonallal — figyelemfelkeltő feliratokhoz.',
        size=0.074, fill='#FF3B30', outline='#FFFFFF', outline_thickness=0.06,
        shadow='#000000', shadow_opacity=0.5, shadow_softness=3.5,
    ),
    _make_preset(
        'Soft Lavender',
        'Nyugodt pasztell levendula kitöltés sötét körvonallal és lágy árnyékkal.',
        size=0.068, fill='#C8B6FF', outline='#1B1530', outline_thickness=0.045,
        shadow='#000000', shadow_opacity=0.55, shadow_softness=4.5,
    ),
    _make_preset(
        'Gold Documentary',
        'Elegáns arany tónus vékony sötét körvonallal — dokumentumfilmekhez, interjúkhoz.',
        size=0.062, fill='#F5C542', outline='#161208', outline_thickness=0.035,
        shadow='#000000', shadow_opacity=0.7, shadow_softness=5.0,
    ),
    # --- Animated styles (14) ---
    _make_preset(
        '⚡ Pop In • White',
        'Gyors, ruganyos nagyítási beúszás (overshoot) fehér szöveggel.',
        size=0.070, fill='#FFFFFF', outline='#000000', outline_thickness=0.05,
        shadow='#000000', shadow_opacity=0.6, shadow_softness=4.0, animation='pop',
    ),
    _make_preset(
        '⚡ Pop In Bold • Yellow',
        'Ütős sárga Shorts/Reels felirat vastag fekete körvonallal és pop-in animációval.',
        size=0.076, fill='#FFE135', outline='#000000', outline_thickness=0.07,
        shadow='#000000', shadow_opacity=0.55, shadow_softness=3.0, animation='pop',
    ),
    _make_preset(
        '⚡ Kinetic Bounce • Mint',
        'Pattogó beérkezés enyhe függőleges rugózással, élénk mentazöld színben.',
        size=0.072, fill='#4FFFB0', outline='#0A1412', outline_thickness=0.05,
        shadow='#000000', shadow_opacity=0.6, shadow_softness=4.0, animation='bounce',
    ),
    _make_preset(
        '⚡ Smooth Fade • White',
        'Letisztult be- és kiúszás (kitöltés, körvonal és árnyék együtt halványodik).',
        size=0.060, fill='#FFFFFF', outline='#000000', outline_thickness=0.035,
        shadow='#000000', shadow_opacity=0.65, shadow_softness=5.0, animation='fade',
    ),
    _make_preset(
        '⚡ Typewriter • White',
        'Gépelő (Write On) karakterenkénti megjelenés a felirat hossza alapján.',
        size=0.064, fill='#FFFFFF', outline='#000000', outline_thickness=0.045,
        shadow='#000000', shadow_opacity=0.6, shadow_softness=4.0, animation='typewriter',
    ),
    _make_preset(
        '⚡ Typewriter • Yellow',
        'Kontrasztos sárga gépelő animáció pörgős beszélőfejes videókhoz.',
        size=0.070, fill='#FFE135', outline='#000000', outline_thickness=0.06,
        shadow='#000000', shadow_opacity=0.55, shadow_softness=3.5, animation='typewriter',
    ),
    _make_preset(
        '⚡ Slide Up • White',
        'Finom lentről felcsúszó beúszás áttűnéssel (megőrzi a sablon pozícióját).',
        size=0.066, fill='#FFFFFF', outline='#000000', outline_thickness=0.045,
        shadow='#000000', shadow_opacity=0.6, shadow_softness=4.0, animation='slide_up',
    ),
    _make_preset(
        '⚡ Slide Up • Coral',
        'Dinamikus korallszínű felcsúszás sötét körvonallal.',
        size=0.070, fill='#FF7A59', outline='#1A0F0C', outline_thickness=0.05,
        shadow='#000000', shadow_opacity=0.6, shadow_softness=4.0, animation='slide_up',
    ),
    _make_preset(
        '⚡ Slide Down • Light Blue',
        'Elegáns fentről lecsúszó megjelenés halványkék színben.',
        size=0.068, fill='#ADD8E6', outline='#0E1726', outline_thickness=0.05,
        shadow='#000000', shadow_opacity=0.6, shadow_softness=4.0, animation='slide_down',
    ),
    _make_preset(
        '⚡ Focus Pull • White',
        'Filmszerű élességállítás (elmosódásból élesbe) áttűnéssel.',
        size=0.068, fill='#FFFFFF', outline='#000000', outline_thickness=0.04,
        shadow='#000000', shadow_opacity=0.55, shadow_softness=4.5, animation='focus_pull',
    ),
    _make_preset(
        '⚡ Tracking Expand • Cream',
        'Visszafogott filmes betűköz-tágulás krémszínű szöveggel.',
        size=0.054, fill='#F4EFE6', outline=None,
        shadow='#000000', shadow_opacity=0.75, shadow_softness=6.0, animation='tracking',
    ),
    _make_preset(
        '⚡ Subtle Zoom • Gold',
        'Dokumentumfilmes lassú ráközelítés a teljes felirat alatt, arany színben.',
        size=0.062, fill='#F5C542', outline='#161208', outline_thickness=0.035,
        shadow='#000000', shadow_opacity=0.7, shadow_softness=5.0, animation='zoom',
    ),
    _make_preset(
        '⚡ Tilt Pop • Red',
        'Energikus, enyhe dőlésszögből bepattanó piros kiemelés fehér körvonallal.',
        size=0.074, fill='#FF3B30', outline='#FFFFFF', outline_thickness=0.06,
        shadow='#000000', shadow_opacity=0.55, shadow_softness=3.5, animation='tilt_pop',
    ),
    _make_preset(
        '⚡ Floating Wiggle • Lavender',
        'Lágy pop-in után finoman lebegő és ringatózó pasztell levendula felirat.',
        size=0.068, fill='#C8B6FF', outline='#1B1530', outline_thickness=0.045,
        shadow='#000000', shadow_opacity=0.55, shadow_softness=4.5, animation='float_wiggle',
    ),
]


def load_presets(custom_path=None):
    """Return built-in presets merged with optional user presets.json entries."""
    presets = copy.deepcopy(BUILTIN_PRESETS)
    candidates = [Path(custom_path)] if custom_path else [
        DATA_DIR / 'presets.json',
    ]
    by_name = {p['name']: idx for idx, p in enumerate(presets)}
    for path in candidates:
        if not path.is_file():
            continue
        try:
            loaded = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(loaded, list):
            continue
        for entry in loaded:
            if not isinstance(entry, dict) or not isinstance(entry.get('name'), str):
                continue
            params = entry.get('params')
            if not isinstance(params, dict):
                continue
            anim = entry.get('animation')
            if anim is not None and anim not in ANIMATION_LABELS:
                anim = None
            normalized = {
                'name': entry['name'].strip(),
                'description': str(entry.get('description', '')),
                'fill': entry.get('fill'),
                'outline': entry.get('outline'),
                'shadow': entry.get('shadow'),
                'animation': anim,
                'params': dict(params),
            }
            if not normalized['name']:
                continue
            if normalized['name'] in by_name:
                presets[by_name[normalized['name']]] = normalized
            else:
                by_name[normalized['name']] = len(presets)
                presets.append(normalized)
    return presets


def preset_preview_html(preset):
    """Render an inline HTML color swatch preview for a built-in Text+ preset."""
    if not preset or (not preset.get('params') and not preset.get('animation')):
        return '<p>A sablon saját stílusát használja (nincs preset felülírás).</p>'
    fill = html.escape(str(preset.get('fill') or '#FFFFFF'), quote=True)
    outline = preset.get('outline')
    name = html.escape(str(preset.get('name') or ''), quote=True)
    desc = html.escape(str(preset.get('description') or ''), quote=True)
    border = f'2px solid {html.escape(str(outline), quote=True)}' if outline else '1px solid #444'
    outline_label = html.escape(str(outline), quote=True) if outline else 'nincs'
    shadow_label = 'be' if preset.get('params', {}).get('Enabled3') else 'ki'
    anim = preset.get('animation')
    anim_line = (
        f'<br><span style="color:#ffd166;font-size:11px;font-weight:bold;">'
        f'⚡ Animáció: {html.escape(ANIMATION_LABELS.get(anim, anim), quote=True)}</span>'
        if anim else ''
    )
    return (
        f'<div align="center" style="background:#1e1e1e;padding:12px;border-radius:6px;border:{border};">'
        f'<span style="color:{fill};font-size:20px;font-weight:bold;">Aa Bb Cc • {name}</span><br>'
        f'<span style="color:#cccccc;font-size:11px;">Kitöltés: {fill} • Körvonal: {outline_label} • Árnyék: {shadow_label}</span>'
        f'{anim_line}<br>'
        f'<span style="color:#aaaaaa;font-size:11px;">{desc}</span>'
        f'</div>'
    )


def window_id():
    # Resolve can host independent Python script sessions in one UIManager.
    # Reusing an ID lets an older dispatcher's callbacks receive new UI events.
    return 'CaptionStudio_' + uuid.uuid4().hex


def api_call(stage, fn, *args):
    """Persist call boundaries: a native Resolve hang cannot be caught by Python."""
    log = LOG_DIR / 'api.jsonl'
    started = time.monotonic()
    def record(event, **fields):
        try:
            LOG_DIR.mkdir(parents=True, exist_ok=True)
            if log.exists() and log.stat().st_size > 2_000_000:
                log.replace(LOG_DIR / 'api.previous.jsonl')
            with log.open('a', encoding='utf-8') as out:
                out.write(json.dumps(dict(stage=stage, event=event, time=datetime.now().isoformat(), **fields)) + '\n')
                out.flush()
                os.fsync(out.fileno())
        except OSError:
            pass  # Diagnostic storage must not interrupt a Resolve call or its rollback.
    record('start')
    try:
        result = fn(*args)
    except Exception as exc:
        record('error', error=type(exc).__name__, seconds=round(time.monotonic()-started,3))
        raise
    record('done', seconds=round(time.monotonic()-started,3))
    return result


def preview_html(path):
    image = Path(path).with_suffix('.jpg')
    if not image.is_file():
        return '<p>Ehhez a Media Pool sablonhoz nincs helyi előnézeti kép.</p>'
    return '<div align="center"><img width="320" height="180" src="%s"><br>%s</div>' % (html.escape(str(image), quote=True), html.escape(Path(path).stem))


class Cancelled(Exception):
    pass


def validate(captions):
    if not captions:
        raise ValueError('Nincs felirat. Előbb olvasd be a feliratsávot.')
    previous = None
    for c in captions:
        if not isinstance(c['start'], int) or not isinstance(c['end'], int):
            raise ValueError('Az időzítés egész képkockákból álljon.')
        if c['end'] <= c['start'] or not c['text'].strip():
            raise ValueError('Üres szöveg vagy hibás időzítés.')
        if previous is not None and c['start'] < previous:
            raise ValueError('Átfedő feliratok: javítsd az időzítést a Resolve-ban.')
        previous = c['end']


def wrap_text(text, width):
    return '\n'.join(textwrap.fill(line, width=width, break_long_words=False,
                                  break_on_hyphens=False) for line in text.split('\n'))


def split_at(caption, left_count):
    words = caption['text'].split()
    if not 0 < left_count < len(words):
        raise ValueError('A vágási pont két szó közé essen.')
    duration = caption['end'] - caption['start']
    if duration < 2:
        raise ValueError('Ez a felirat túl rövid a kettévágáshoz.')
    weights = [len(w) + 1 for w in words]
    cut = caption['start'] + max(1, min(duration - 1,
        round(duration * sum(weights[:left_count]) / sum(weights))))
    return [dict(start=caption['start'], end=cut, text=' '.join(words[:left_count])),
            dict(start=cut, end=caption['end'], text=' '.join(words[left_count:]))]


def segment_caption(caption, max_chars, max_words):
    words = caption['text'].split()
    groups, current = [], []
    for word in words:
        if current and (len(current) >= max_words or
                        len(' '.join(current + [word])) > max_chars):
            groups.append(current)
            current = []
        current.append(word)
    if current:
        groups.append(current)
    if len(groups) > caption['end'] - caption['start']:
        raise ValueError('Túl sok rész jutna egy túl rövid feliratra.')
    result, rest = [], dict(caption)
    for group in groups[:-1]:
        left, rest = split_at(rest, len(group))
        result.append(left)
    return result + [rest]


def color_style(value):
    value = value.strip()
    if value.startswith('#'):
        value = value[1:]
    if len(value) != 6 or any(c not in '0123456789abcdefABCDEF' for c in value):
        raise ValueError('A szín hatjegyű HEX-kód legyen, például #ADD8E6.')
    return dict(zip(('Red1', 'Green1', 'Blue1'), [int(value[i:i+2], 16) / 255 for i in (0, 2, 4)]))


def color_note(name):
    if name in ('SC-35-Highlight Line', 'SC-9-Neon'):
        return 'Részleges színezés: ennél a stílusnál az effekt/színátmenet saját színeket is megtart; nem lesz egységes a megadott szín.'
    if name in ('SC-1-Kinetic Pop In', 'SC-69-Focus Pull'):
        return 'Halványkék kitöltés képkockán ellenőrizve. Az effekt, körvonal és árnyék a sablon szerint marad.'
    return 'Az első kitöltésszín módosul. Az effektek/színátmenetek eltérhetnek; ennél a sablonnál a színhelyesség nincs képpel ellenőrizve.'


def values(obj):
    return list(obj.values()) if isinstance(obj, dict) else list(obj or [])


def text_node(item):
    comp = api_call('fusion.comp', item.GetFusionCompByIndex, 1)
    if not comp:
        raise ValueError('A sablon nem tartalmaz Fusion kompozíciót.')
    # Discover inputs using metadata, without evaluating arbitrary nodes.
    # GetInput('StyledText') during discovery hung the host in a live test.
    candidates = []
    for node in values(api_call('fusion.tools', comp.GetToolList, False)):
        inputs = values(api_call('fusion.inputs.list', node.GetInputList, 'Text'))
        for control in inputs:
            attrs = api_call('fusion.input.attrs', control.GetAttrs) or {}
            if attrs.get('INPS_ID') == 'StyledText':
                candidates.append(node)
                break
    if len(candidates) > 1:
        # Layered styles may share one text source through instances/modifiers.
        targets = [text_target(n) for n in candidates]
        keys = [(n.GetAttrs().get('TOOLS_Name'), field) for n, field in targets]
        if keys[0][0] and len(set(keys)) == 1:
            return next((n for n in candidates if n.GetAttrs().get('TOOLS_Name') == 'Template'), candidates[0])
    if len(candidates) != 1:
        raise ValueError('A sablonhoz pontosan egy elérhető szövegmező szükséges. Válassz másik stílust vagy egyszerű Text+ sablont.')
    return candidates[0]


def local_styles(root=None):
    use_library = root is None
    root = Path(root) if root else Path.home() / 'Downloads'
    paths = sorted(root.glob('Snap-Captions-*/Snap-Captions/Templates/For Resolve 20/*.drb'))
    # Prefer the newest matching package when a style occurs in multiple downloads.
    unique = {p.stem: p for p in paths}
    if use_library:
        unique.update({p.stem: p for p in (DATA_DIR / 'Templates').glob('*.drb')})
    return [(name, str(path)) for name, path in sorted(unique.items())]


def text_target(node):
    """Follow text modifiers to their unevaluated source, preserving animation."""
    field = 'StyledText'
    seen = set()
    for depth in range(32):
        controls = values(api_call('fusion.target.inputs', node.GetInputList, 'Text'))
        matches = [c for c in controls if (api_call('fusion.target.attrs', c.GetAttrs) or {}).get('INPS_ID') == field]
        if len(matches) != 1:
            raise ValueError('A sablon szövegforrása nem azonosítható egyértelműen.')
        output = api_call('fusion.target.connection', matches[0].GetConnectedOutput)
        if not output:
            return node, field
        node = api_call('fusion.target.upstream', output.GetTool)
        attrs = api_call('fusion.target.toolattrs', node.GetAttrs) or {}
        identity = attrs.get('TOOLS_Name')
        if identity in seen or attrs.get('TOOLS_RegID') not in ('StyledTextCLS', 'StyledTextFollower'):
            raise ValueError('Nem támogatott vagy körkörös szöveganimáció a sablonban.')
        seen.add(identity)
        field = 'Text'
    raise ValueError('Túl hosszú szöveganimációs lánc.')


def pool_clips(folder):
    clips = values(folder.GetClipList())
    for child in values(folder.GetSubFolderList()):
        clips.extend(pool_clips(child))
    return clips


def import_style(pool, path):
    if Path(path).stem in ('SC-52-Random Angle Pop', 'SC-6-Fire'):
        raise ValueError('Ez a stílus még nem ment át a képkimeneti ellenőrzésen. Válassz másik stílust.')
    root = pool.GetRootFolder()
    current = pool.GetCurrentFolder()
    def relevant():
        # Resolve imports bins under the selected folder, not necessarily root.
        # Limit discovery to Snap bins; do not walk the entire project's media.
        folders = []
        for parent in (root, current):
            if parent:
                folders.extend(f for f in values(parent.GetSubFolderList())
                               if 'snap captions' in f.GetName().lower())
        if current and 'snap captions' in current.GetName().lower():
            folders.append(current)
        return {c.GetUniqueId(): c for f in folders for c in pool_clips(f)}
    before = set(relevant())
    if not api_call('style.import', pool.ImportFolderFromFile, path):
        raise RuntimeError('Nem sikerült importálni a választott stílust.')
    added = [c for uid, c in relevant().items() if uid not in before]
    titles = [c for c in added if c.GetClipProperty('Type') == 'Fusion Title']
    if len(titles) != 1:
        raise ValueError('Válaszd ki a behozott sablont a Media Pool aktuális mappájából.')
    return titles[0]


def frame_plan(duration, template_fps, timeline_fps):
    """Bound host rounding without permitting an overrun of the source subtitle."""
    if not all(math.isfinite(v) and v > 0 for v in (template_fps, timeline_fps)):
        raise ValueError('A sablon vagy az idővonal képkockasebessége érvénytelen.')
    source_frames = max(1, math.floor(duration * template_fps / timeline_fps + 1e-9))
    exact = source_frames * timeline_fps / template_fps
    minimum = max(1, math.floor(exact + 1e-9))
    maximum = min(duration, math.ceil(exact - 1e-9))
    if minimum > maximum:
        raise ValueError('A felirat túl rövid a sablon képkockasebességéhez.')
    return source_frames, minimum, maximum


def verify_frames(clip, start, minimum, maximum):
    actual_start = float(clip.GetStart())
    actual_duration = float(clip.GetDuration())
    if (not math.isfinite(actual_start) or not math.isfinite(actual_duration)
            or abs(actual_start - start) > 1e-6
            or abs(actual_duration - round(actual_duration)) > 1e-6
            or not minimum <= actual_duration <= maximum):
        raise RuntimeError('Eltérő sablonidőzítés: kezdés %s, megengedett hossz %s–%s frame; kapott %s/%s.'
                           % (start, minimum, maximum, actual_start, actual_duration))


def generate_steps(resolve, source, source_track, captions, template, style=None, cancelled=None, hide_source=True, animation=None):
    """Append to a new track on the original timeline; rollback only our clips."""
    validate(captions)
    project = resolve.GetProjectManager().GetCurrentProject()
    active = project.GetCurrentTimeline() if project else None
    if not active or active.GetUniqueId() != source.GetUniqueId():
        raise ValueError('Másik idővonal aktív. Olvasd be újra a feliratokat.')
    if project.IsRenderingInProgress():
        raise ValueError('Renderelés folyamatban. A generálást a render befejezése után indítsd.')
    pool, target = project.GetMediaPool(), source
    timeline_fps = float(target.GetSettings()['timelineFrameRate'])
    template_fps = float(template.GetClipProperty('FPS') or timeline_fps)
    if not all(math.isfinite(v) and v > 0 for v in (timeline_fps, template_fps)):
        raise ValueError('A sablon vagy az idővonal képkockasebessége érvénytelen.')
    plans = [frame_plan(c['end'] - c['start'], template_fps, timeline_fps) for c in captions]
    old_enabled = target.GetIsTrackEnabled('subtitle', source_track)
    track, created = None, []
    try:
        if not api_call('track.add', target.AddTrack, 'video'):
            raise RuntimeError('Nem sikerült új videósávot létrehozni.')
        track = target.GetTrackCount('video')
        label = 'Caption Studio' if hide_source else 'Caption Studio PRÓBA'
        target.SetTrackName('video', track, label + ' ' + datetime.now().strftime('%H:%M:%S'))
        yield (0, len(captions))
        for number, (c, plan) in enumerate(zip(captions, plans), 1):
            if cancelled and cancelled():
                raise Cancelled('Megszakítva; az új klipek visszavonva.')
            active = project.GetCurrentTimeline()
            if not active or active.GetUniqueId() != source.GetUniqueId():
                raise RuntimeError('Generálás közben megváltozott az aktív idővonal.')
            source_duration, minimum_duration, maximum_duration = plan
            clips = values(api_call('clip.append', pool.AppendToTimeline, [{
                'mediaPoolItem': template, 'startFrame': 0, 'endFrame': source_duration,
                'recordFrame': c['start'], 'trackIndex': track, 'mediaType': 1}]))
            created.extend(clips)
            if len(clips) != 1:
                raise RuntimeError('A sablon beszúrása sikertelen.')
            clip = clips[0]
            # Fusion Titles in the installed Resolve use an exclusive end frame.
            api_call('clip.verify_frames', verify_frames, clip, c['start'], minimum_duration, maximum_duration)
            node = text_node(clip)
            writer, text_field = text_target(node)
            if api_call('fusion.text.write', writer.SetInput, text_field, c['text']) is False:
                raise RuntimeError('Nem sikerült beállítani a sablon szövegét.')
            if api_call('fusion.text.verify', writer.GetInput, text_field) != c['text']:
                raise RuntimeError('A szöveg visszaellenőrzése eltérést mutat.')
            applied_style = dict(style or {})
            if 'Font' not in applied_style and api_call('fusion.font.read', node.GetInput, 'Font') == 'Gobold':
                # Gobold is absent from the local package; preserve the effect with Anton.
                applied_style.update(Font='Anton', Style='Regular')
            for key, value in applied_style.items():
                if api_call('fusion.style.write', node.SetInput, key, value) is False:
                    raise RuntimeError('Nem állítható stílusmező: ' + key)
                if key in ('Red1', 'Green1', 'Blue1'):
                    actual = api_call('fusion.color.verify', node.GetInput, key)
                    if not isinstance(actual, (int, float)) or not math.isfinite(actual) or abs(actual - value) > 1e-5:
                        raise RuntimeError('A sablon nem engedi a szín felülírását: ' + key)
            if animation:
                if animation in ('tilt_pop', 'float_wiggle'):
                    if api_call('fusion.style.write', node.SetInput, 'LayoutRotation', 1) is False:
                        raise RuntimeError('Nem állítható stílusmező: LayoutRotation')
                base_size = float(applied_style.get('Size', 0.068))
                base_center = read_center(node) if animation in ('bounce', 'slide_up', 'slide_down', 'float_wiggle') else (0.5, 0.5)
                exprs = build_animation_expressions(
                    animation,
                    timeline_fps=timeline_fps,
                    base_size=base_size,
                    base_center=base_center,
                    has_outline=bool(applied_style.get('Enabled2')),
                    has_shadow=bool(applied_style.get('Enabled3')),
                    base_shadow_opacity=float(applied_style.get('Opacity3', 0.6)),
                    base_char_spacing=float(applied_style.get('CharacterSpacing', 1.0)),
                )
                for field, expr in exprs.items():
                    apply_expression(node, field, expr)
            yield (number, len(captions))
        if cancelled and cancelled():
            raise Cancelled('Megszakítva; az új klipek visszavonva.')
        if hide_source and not target.SetTrackEnable('subtitle', source_track, False):
            raise RuntimeError('A forrásfeliratsávot nem sikerült elrejteni.')
        return target
    except Exception as exc:
        errors = []
        if created and not api_call('rollback.clips', target.DeleteClips, created, False):
            errors.append('az új klipek egy részét nem sikerült visszavonni')
        if track is not None:
            remaining = values(target.GetItemListInTrack('video', track))
            if not remaining:
                if not api_call('rollback.track', target.DeleteTrack, 'video', track):
                    errors.append('az üres új sáv megmaradt')
            else:
                errors.append('az új sávon megmaradt klipeket ellenőrizd')
        if not target.SetTrackEnable('subtitle', source_track, old_enabled):
            errors.append('a forrásfeliratsáv láthatóságát ellenőrizd')
        if errors:
            raise RuntimeError(str(exc) + ' Visszavonás: ' + '; '.join(errors)) from exc
        raise


def generate(*args, **kwargs):
    steps = generate_steps(*args, **kwargs)
    while True:
        try:
            next(steps)
        except StopIteration as done:
            return done.value


class Studio:
    def __init__(self, resolve, fusion, bmd):
        self.resolve, self.fusion = resolve, fusion
        self.caps, self.undo, self.templates = [], [], []
        self.presets = load_presets()
        self.source, self.source_track = None, None
        self.imported_styles = {}
        self.job = None
        self.cancel_requested = False
        self.ui = ui = fusion.UIManager
        self.dispatcher = bmd.UIDispatcher(ui)
        self.id = window_id()
        self.running = False
        self.win = self.dispatcher.AddWindow(
            {'ID': self.id, 'WindowTitle': 'Caption Studio • Feliratok • ' + BUILD, 'Geometry': [160, 50, 1050, 950], 'Events': {'ContinueGeneration': True}},
            ui.VGroup([
                ui.Label({'Text': 'Feliratsáv → szerkesztés → saját Text+ stílus', 'Weight': 0}),
                ui.HGroup({'Weight': 0}, [
                    ui.Label({'Text': 'Feliratsáv száma:'}),
                    ui.SpinBox({'ID': 'Track', 'Minimum': 1, 'Maximum': 99, 'Value': 1}),
                    ui.Button({'ID': 'Read', 'Text': 'Beolvasás az aktív idővonalról'}),
                    ui.Button({'ID': 'Save', 'Text': 'Szerkesztés mentése…'}),
                    ui.Button({'ID': 'Open', 'Text': 'Mentés megnyitása…'})]),
                ui.HGroup({'Weight': 0}, [
                    ui.Button({'ID': 'QuickSave', 'Text': 'Gyorsmentés ehhez a feliratsávhoz'}),
                    ui.Button({'ID': 'QuickOpen', 'Text': 'Gyorsmentés visszatöltése'})]),
                ui.HGroup({'Weight': 0}, [
                    ui.Label({'Text': 'Max. karakter / felirat:'}),
                    ui.SpinBox({'ID': 'Chars', 'Minimum': 4, 'Maximum': 160, 'Value': 32}),
                    ui.Label({'Text': 'Max. szó:'}),
                    ui.SpinBox({'ID': 'Words', 'Minimum': 1, 'Maximum': 40, 'Value': 6}),
                    ui.Button({'ID': 'Segment', 'Text': 'Feliratok újratagolása'}),
                    ui.Button({'ID': 'Undo', 'Text': 'Visszavonás'})]),
                ui.Label({'Text': 'Újratagoláskor a feliraton belüli időzítés becsült; nincs szóidőzítés. Az eredeti szünetek megmaradnak.', 'Weight': 0}),
                ui.Tree({'ID': 'List', 'ColumnCount': 4, 'RootIsDecorated': False, 'SelectionMode': 'SingleSelection'}),
                ui.Label({'Text': 'Kijelölt felirat szövege • Enter = sortörés a képen', 'Weight': 0}),
                ui.TextEdit({'ID': 'Text', 'AcceptRichText': False, 'Weight': 0.4}),
                ui.HGroup({'Weight': 0}, [
                    ui.Button({'ID': 'Apply', 'Text': 'Szöveg alkalmazása'}),
                    ui.Label({'Text': 'Vágás ennyi szó után:'}),
                    ui.SpinBox({'ID': 'Cut', 'Minimum': 1, 'Maximum': 100, 'Value': 3}),
                    ui.Button({'ID': 'Split', 'Text': 'Kettévágás'}),
                    ui.Button({'ID': 'Merge', 'Text': 'Összevonás a következővel'}),
                    ui.Button({'ID': 'Delete', 'Text': 'Törlés'})]),
                ui.HGroup({'Weight': 0}, [
                    ui.Label({'Text': 'Karakter / képi sor:'}),
                    ui.SpinBox({'ID': 'Width', 'Minimum': 4, 'Maximum': 100, 'Value': 28}),
                    ui.Button({'ID': 'Wrap', 'Text': 'Sortördelés minden feliraton'}),
                    ui.Button({'ID': 'Templates', 'Text': 'Stíluslista frissítése'})]),
                ui.Label({'Text': 'Stílus: saját Text+ / Fusion Title a Media Poolból vagy helyi .drb sabloncsomag. Karaoke szóidőzítés még nem támogatott.', 'Weight': 0}),
                ui.ComboBox({'ID': 'Template', 'Weight': 0}),
                ui.HGroup({'Weight': 0}, [
                    ui.Label({'Text': 'Beépített Text+ stílus preset:'}),
                    ui.ComboBox({'ID': 'Preset', 'Weight': 1})]),
                ui.Label({'ID': 'Preview', 'Text': 'Válassz stílust vagy presetet az előnézethez.', 'Weight': 0, 'MinimumSize': [340, 185]}),
                ui.CheckBox({'ID': 'OneOnly', 'Text': 'Próba: csak az első felirat (első teszthez ajánlott)', 'Checked': True, 'Weight': 0}),
                ui.HGroup({'Weight': 0}, [
                    ui.CheckBox({'ID': 'Override', 'Text': 'Sablon betűtípusának/méretének felülírása', 'Checked': False}),
                    ui.LineEdit({'ID': 'Font', 'Text': 'Arial', 'PlaceholderText': 'Betűtípus'}),
                    ui.LineEdit({'ID': 'FontStyle', 'Text': 'Bold', 'PlaceholderText': 'Betűváltozat'}),
                    ui.Label({'Text': 'Méret (ezrelék):'}),
                    ui.SpinBox({'ID': 'Size', 'Minimum': 5, 'Maximum': 300, 'Value': 65})]),
                ui.HGroup({'Weight': 0}, [
                    ui.CheckBox({'ID': 'ColorOverride', 'Text': 'Saját kitöltésszín', 'Checked': False}),
                    ui.LineEdit({'ID': 'ColorHex', 'Text': '#ADD8E6', 'PlaceholderText': '#RRGGBB'}),
                    ui.Button({'ID': 'LightBlue', 'Text': 'Halványkék'}),
                    ui.Label({'ID': 'ColorSample', 'Text': '', 'MinimumSize': [150, 24]})]),
                ui.Label({'ID': 'ColorNote', 'Text': '', 'WordWrap': True, 'Weight': 0}),
                ui.Label({'Text': 'A JPG előnézet az eredeti sablon képe; a saját színt nem mutatja. Eltérő fps-nél a végpont lefelé kerekedik.', 'Weight': 0}),
                ui.Button({'ID': 'Build', 'Text': 'Feliratok elkészítése az EREDETI idővonal új sávján', 'Weight': 0}),
                ui.Button({'ID': 'Continue', 'Hidden': True}),
                ui.Button({'ID': 'Cancel', 'Text': 'Generálás megszakítása és visszavonása', 'Enabled': False, 'Weight': 0}),
                ui.Button({'ID': 'Exit', 'Text': 'Bezárás', 'Weight': 0}),
                ui.Label({'ID': 'Status', 'Text': 'Olvasd be a Resolve-ban elkészült feliratsávot.', 'WordWrap': True, 'Weight': 0})]))
        self.it = self.win.GetItems()
        self.it['List'].SetHeaderLabels(['#', 'Kezdő frame', 'Záró frame', 'Szöveg'])
        for i, width in enumerate([45, 110, 110, 700]):
            self.it['List'].ColumnWidth[i] = width
        actions = {'Read': self.read, 'Apply': self.apply, 'Split': self.split,
                   'Merge': self.merge, 'Delete': self.delete, 'Undo': self.revert,
                   'Segment': self.segment, 'Wrap': self.wrap, 'Templates': self.scan,
                   'Build': self.build, 'Save': self.save, 'Open': self.open,
                   'QuickSave': self.quick_save, 'QuickOpen': self.quick_open}
        for key, action in actions.items():
            self.win.On[key].Clicked = self.guard(action)
        self.win.On['List'].CurrentItemChanged = self.guard(self.select)
        self.win.On['Template'].CurrentIndexChanged = self.guard(self.preview)
        self.win.On['Preset'].CurrentIndexChanged = self.guard(self.preview)
        self.win.On['Cancel'].Clicked = self.cancel
        self.win.On['Continue'].Clicked = self.tick
        self.win.On[self.id].Close = self.close
        self.win.On['Exit'].Clicked = self.close
        self.win.On['LightBlue'].Clicked = self.guard(self.light_blue)
        self.win.On['ColorHex'].TextChanged = self.guard(self.color_preview)
        for preset in self.presets:
            self.it['Preset'].AddItem(preset['name'])
        self.color_preview()
        self.scan()

    def light_blue(self):
        self.it['ColorHex'].Text = '#ADD8E6'
        self.it['ColorOverride'].Checked = True
        self.color_preview()

    def color_preview(self):
        value = self.it['ColorHex'].Text.strip()
        try:
            color_style(value)
        except ValueError:
            self.it['ColorSample'].Text = 'Hibás HEX-kód'
            return
        value = '#' + value.lstrip('#').upper()
        self.it['ColorSample'].Text = '<span style="color:%s">████ %s</span>' % (value, value)

    def guard(self, fn):
        def run(ev):
            try:
                fn()
            except Exception as exc:
                self.it['Status'].Text = 'Hiba: ' + str(exc)
                if not isinstance(exc, ValueError):
                    traceback.print_exc()
        return run

    def current(self):
        project = self.resolve.GetProjectManager().GetCurrentProject()
        tl = project.GetCurrentTimeline() if project else None
        if not tl:
            raise ValueError('Nyiss meg egy projektet és egy idővonalat.')
        return tl

    def index(self):
        row = self.it['List'].CurrentItem()
        if not row:
            raise ValueError('Jelölj ki egy feliratot.')
        return int(row.Text[0]) - 1

    def remember(self):
        self.undo.append(copy.deepcopy(self.caps))
        self.undo = self.undo[-50:]

    def refresh(self):
        tree = self.it['List']
        tree.Clear()
        for i, c in enumerate(self.caps):
            row = tree.NewItem()
            for col, value in enumerate([i + 1, c['start'], c['end'], c['text'].replace('\n', ' ↵ ')]):
                row.Text[col] = str(value)
            tree.AddTopLevelItem(row)
        self.it['Text'].PlainText = ''
        self.it['Status'].Text = str(len(self.caps)) + ' felirat. A Resolve csak az elkészítés gombbal módosul.'

    def read(self):
        tl = self.current()
        track = int(self.it['Track'].Value)
        if track > tl.GetTrackCount('subtitle'):
            raise ValueError('Nincs ilyen feliratsáv az aktív idővonalon.')
        caps = [dict(start=round(x.GetStart()), end=round(x.GetEnd()), text=x.GetName())
                for x in values(tl.GetItemListInTrack('subtitle', track))]
        caps.sort(key=lambda c: c['start'])
        validate(caps)
        # Retain prior edits via undo if the same source is reloaded.
        if self.source and self.source.GetUniqueId() == tl.GetUniqueId() and self.source_track == track:
            self.remember()
        else:
            self.undo = []
        self.source, self.source_track, self.caps = tl, track, caps
        self.refresh()

    def select(self):
        row = self.it['List'].CurrentItem()
        if row:
            self.it['Text'].PlainText = self.caps[int(row.Text[0]) - 1]['text']

    def apply(self):
        i, text = self.index(), self.it['Text'].PlainText.strip()
        if not text:
            raise ValueError('A szöveg nem lehet üres; használd a Törlés gombot.')
        self.remember()
        self.caps[i]['text'] = text
        self.refresh()

    def split(self):
        i = self.index()
        c = dict(self.caps[i], text=self.it['Text'].PlainText.strip())
        parts = split_at(c, int(self.it['Cut'].Value))
        self.remember()
        self.caps[i:i + 1] = parts
        self.refresh()

    def merge(self):
        i = self.index()
        if i + 1 >= len(self.caps):
            raise ValueError('Nincs következő felirat.')
        self.remember()
        a, b = self.caps[i:i + 2]
        self.caps[i:i + 2] = [dict(start=a['start'], end=b['end'], text=a['text'] + ' ' + b['text'])]
        self.refresh()

    def delete(self):
        i = self.index()
        self.remember()
        del self.caps[i]
        self.refresh()

    def revert(self):
        if self.undo:
            self.caps = self.undo.pop()
            self.refresh()

    def segment(self):
        validate(self.caps)
        result = []
        for c in self.caps:
            result.extend(segment_caption(c, int(self.it['Chars'].Value), int(self.it['Words'].Value)))
        validate(result)
        self.remember()
        self.caps = result
        self.refresh()

    def wrap(self):
        self.remember()
        for c in self.caps:
            c['text'] = wrap_text(' '.join(c['text'].split()), int(self.it['Width'].Value))
        self.refresh()

    def scan(self):
        self.templates = []
        combo = self.it['Template']
        combo.Clear()
        project = self.resolve.GetProjectManager().GetCurrentProject()
        if not project:
            raise ValueError('Nyiss meg egy projektet.')
        pool = project.GetMediaPool()
        for name, path in local_styles():
            if name in ('SC-52-Random Angle Pop', 'SC-6-Fire'):
                continue
            self.templates.append(('file', path))
            combo.AddItem('Snap • ' + name + (' — Anton betűvel' if name == 'SC-69-Focus Pull' else ''))
        # Only scan the selected folder; do not traverse thousands of source clips.
        folder = pool.GetCurrentFolder()
        for clip in values(folder.GetClipList()):
            if clip.GetClipProperty('Type') == 'Fusion Title' and clip.GetName() not in ('SC-52-Random Angle Pop', 'SC-6-Fire'):
                self.templates.append(('pool', clip))
                combo.AddItem('Media Pool • ' + clip.GetName())
        self.preview()
        self.it['Status'].Text = str(len(self.templates)) + ' választható stílus/sablon.'

    def preview(self):
        preset_idx = int(self.it['Preset'].CurrentIndex) if 'Preset' in self.it else 0
        preset = self.presets[preset_idx] if 0 <= preset_idx < len(self.presets) else None
        idx = int(self.it['Template'].CurrentIndex)
        if not 0 <= idx < len(self.templates):
            self.it['Preview'].Text = preset_preview_html(preset) if preset and preset.get('params') else 'Válassz stílust.'
            self.it['ColorNote'].Text = preset['description'] if preset else ''
            return
        kind, value = self.templates[idx]
        note = color_note(Path(value).stem if kind == 'file' else value.GetName())
        if preset and preset.get('params'):
            self.it['Preview'].Text = preset_preview_html(preset)
            self.it['ColorNote'].Text = preset['description'] + ' • ' + note
        else:
            self.it['ColorNote'].Text = note
            self.it['Preview'].Text = preview_html(value) if kind == 'file' else 'Saját Media Pool sablon — válassz fentről beépített Text+ presetet, vagy használd a sablon saját stílusát.'

    def busy(self, enabled):
        for key in ('Build','Read','Open','Save','QuickSave','QuickOpen','Templates','Template','Preset','Apply','Split','Merge','Delete','Undo','Segment','Wrap','OneOnly'):
            if key in self.it:
                self.it[key].Enabled = not enabled
        self.it['Cancel'].Enabled = enabled

    def close(self, ev):
        if self.job:
            self.cancel(ev)
        if not self.job:
            self.dispatcher.ExitLoop()

    def cancel(self, ev):
        self.cancel_requested = True
        # UI callbacks run serially. At this point no native call is in flight.
        # Advance past any initial yield so cancellation also works if a queued
        # continuation was not delivered by the host.
        while self.job:
            self.tick(ev, schedule=False)

    def build(self):
        if self.job:
            return
        if not self.source:
            raise ValueError('Előbb olvasd be a feliratokat.')
        validate(self.caps)
        idx = int(self.it['Template'].CurrentIndex)
        if not 0 <= idx < len(self.templates):
            raise ValueError('Válassz stílust.')
        project = self.resolve.GetProjectManager().GetCurrentProject()
        if project.IsRenderingInProgress():
            raise ValueError('Renderelés közben nem indul generálás vagy stílusimport.')
        if self.current().GetUniqueId() != self.source.GetUniqueId():
            raise ValueError('Másik idővonal aktív. Olvasd be újra a feliratokat.')
        kind, value = self.templates[idx]
        style = {}
        animation = None
        preset_idx = int(self.it['Preset'].CurrentIndex) if 'Preset' in self.it else 0
        if 0 <= preset_idx < len(self.presets):
            selected_preset = self.presets[preset_idx]
            style.update(selected_preset.get('params') or {})
            animation = selected_preset.get('animation')
        if self.it['Override'].Checked:
            style.update({'Font': self.it['Font'].Text, 'Style': self.it['FontStyle'].Text,
                          'Size': self.it['Size'].Value / 1000.0})
        if self.it['ColorOverride'].Checked:
            style.update(color_style(self.it['ColorHex'].Text))
        style = style or None
        self.sample_only = bool(self.it['OneOnly'].Checked)
        caps = copy.deepcopy(self.caps[:1] if self.sample_only else self.caps)
        def work():
            yield (0, len(caps))
            if self.cancel_requested:
                raise Cancelled('Megszakítva.')
            current_project = self.resolve.GetProjectManager().GetCurrentProject()
            if not current_project or current_project.GetUniqueId() != project.GetUniqueId() or self.current().GetUniqueId() != self.source.GetUniqueId():
                raise ValueError('Megváltozott az aktív projekt vagy idővonal. Olvasd be újra a feliratokat.')
            if kind == 'file':
                key = (project.GetUniqueId(), value)
                if key not in self.imported_styles:
                    self.imported_styles[key] = import_style(project.GetMediaPool(), value)
                template = self.imported_styles[key]
            else:
                template = value
            return (yield from generate_steps(self.resolve, self.source, self.source_track, caps,
                        template, style, lambda: self.cancel_requested,
                        hide_source=not self.sample_only, animation=animation))
        self.cancel_requested = False
        self.job = work()
        self.busy(True)
        self.it['Status'].Text = 'Előkészítés…'
        self.it['Continue'].QueueEvent('Clicked', {})

    def tick(self, ev, schedule=True):
        if self.job is None:
            return
        try:
            done, total = next(self.job)
            self.it['Status'].Text = 'Generálás: %s / %s felirat' % (done, total)
            if schedule:
                self.it['Continue'].QueueEvent('Clicked', {})
        except StopIteration:
            self.job = None
            self.busy(False)
            self.it['Status'].Text = ('Próba kész: egy felirat az eredeti idővonal új sávján. A forrásfeliratsáv látható maradt.' if self.sample_only else 'Kész: az eredeti idővonal új sávján. A forrásfeliratsáv elrejtve.')
        except Exception as exc:
            self.job = None
            self.busy(False)
            self.it['Status'].Text = 'Hiba: ' + str(exc)
            if not isinstance(exc, Cancelled):
                traceback.print_exc()

    def write_save(self, path):
        import tempfile
        path = Path(path)
        validate(self.caps)
        data = {'version': 1, 'timeline_id': self.source.GetUniqueId(),
                'track': self.source_track, 'captions': self.caps}
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
            temp = Path(out.name)
        try:
            temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)
        self.it['Status'].Text = 'Mentve: ' + str(path)

    def quick_path(self, timeline, track):
        return DATA_DIR / 'Mentesek' / (str(uuid.uuid5(uuid.NAMESPACE_URL, str(timeline.GetUniqueId()))) + '-' + str(track) + '.json')

    def quick_save(self):
        validate(self.caps)
        path = self.quick_path(self.source, self.source_track)
        path.parent.mkdir(parents=True, exist_ok=True)
        self.write_save(path)

    def quick_open(self):
        tl = self.current()
        path = self.quick_path(tl, int(self.it['Track'].Value))
        if not path.is_file():
            raise ValueError('Ehhez az idővonalhoz és feliratsávhoz még nincs gyorsmentés.')
        self.load_save(tl, path)

    def save(self):
        validate(self.caps)
        path = self.fusion.RequestFile('', '', {'FReqB_Saving': True, 'FReqS_Filter': '*.json'})
        if path:
            self.write_save(path)

    def open(self):
        tl = self.current()
        path = self.fusion.RequestFile('', '', {'FReqS_Filter': '*.json'})
        if not path:
            return
        self.load_save(tl, path)

    def load_save(self, tl, path):
        data = json.loads(Path(path).read_text(encoding='utf-8'))
        if data.get('version') != 1 or data.get('timeline_id') != tl.GetUniqueId():
            raise ValueError('Ez a mentés másik idővonalhoz vagy másik fájlformátumhoz tartozik.')
        validate(data['captions'])
        track = data['track']
        if not isinstance(track, int) or not 1 <= track <= tl.GetTrackCount('subtitle'):
            raise ValueError('A mentett forrásfeliratsáv már nem létezik.')
        if self.source and self.source.GetUniqueId() == tl.GetUniqueId() and self.source_track == track:
            self.remember()
        else:
            self.undo = []
        self.source, self.source_track, self.caps = tl, track, data['captions']
        self.it['Track'].Value = track
        self.refresh()

    def run(self):
        if self.running:
            self.win.Show()
            self.win.Raise()
            return
        self.running = True
        try:
            self.win.Show()
            self.dispatcher.RunLoop()
        finally:
            self.running = False
            self.win.Hide()


def launch(resolve, fusion, bmd):
    # Workflow invocations may get fresh globals. Keep the owning dispatcher
    # with its callbacks so a closed window can restart its event loop.
    session_key = '_caption_studio_session_' + BUILD
    session = sys.modules.setdefault(session_key, types.ModuleType(session_key))
    app = getattr(session, 'app', None)
    if app is None:
        app = session.app = Studio(resolve, fusion, bmd)
    else:
        # A reopened window retains its edits and callbacks after plugin updates.
        app.build.__func__.__globals__.update(import_style=import_style,
                                             generate_steps=generate_steps)
    app.run()


# Resolve workflow scripts may run in a shared console namespace rather than __main__.
if all(name in globals() for name in ('resolve', 'fusion', 'bmd')):
    launch(resolve, fusion, bmd)
