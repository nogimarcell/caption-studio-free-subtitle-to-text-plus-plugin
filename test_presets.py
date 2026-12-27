import json
import math
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import CaptionStudio as cs
import test_caption_studio


def eval_fusion_expr(expr, time_val, render_start, render_end):
    """Evaluate a Fusion SimpleExpression safely in Python for math checks."""
    env = {
        '__builtins__': {},
        'time': float(time_val),
        'comp': SimpleNamespace(RenderStart=float(render_start), RenderEnd=float(render_end)),
        'min': min,
        'max': max,
        'sin': math.sin,
        'cos': math.cos,
        'Point': lambda x, y: (float(x), float(y)),
        'iif': lambda cond, a, b: a if cond else b,
    }
    return eval(expr, env, {})


class PresetsAndPlatformTest(unittest.TestCase):
    setUp = test_caption_studio.CaptionsTest.setUp

    def test_default_data_dir_per_platform(self):
        with patch.object(cs.sys, 'platform', 'darwin'):
            p = cs.default_data_dir()
            self.assertEqual(p.parts[-3:], ('Library', 'Application Support', 'Caption Studio'))
        with patch.object(cs.sys, 'platform', 'win32'), patch.dict(cs.os.environ, {'APPDATA': '/tmp/appdata'}):
            p = cs.default_data_dir()
            self.assertEqual(p, Path('/tmp/appdata') / 'Caption Studio')
        with patch.object(cs.sys, 'platform', 'linux'), patch.dict(cs.os.environ, {'XDG_DATA_HOME': '/tmp/xdg'}):
            p = cs.default_data_dir()
            self.assertEqual(p, Path('/tmp/xdg') / 'caption-studio')

    def test_builtin_presets_have_valid_scalar_params(self):
        self.assertGreaterEqual(len(cs.BUILTIN_PRESETS), 25)
        self.assertEqual(cs.BUILTIN_PRESETS[0]['params'], {})
        self.assertIsNone(cs.BUILTIN_PRESETS[0]['animation'])
        names = [p['name'] for p in cs.BUILTIN_PRESETS]
        self.assertEqual(len(names), len(set(names)))
        animated = [p for p in cs.BUILTIN_PRESETS if p.get('animation')]
        self.assertGreaterEqual(len(animated), 14)
        for preset in cs.BUILTIN_PRESETS[1:]:
            with self.subTest(preset=preset['name']):
                params = preset['params']
                self.assertTrue(0.01 <= params['Size'] <= 0.3)
                for key in ('Red1', 'Green1', 'Blue1', 'Red2', 'Green2', 'Blue2', 'Red3', 'Green3', 'Blue3', 'Opacity3'):
                    if key in params:
                        self.assertIsInstance(params[key], (int, float))
                        self.assertTrue(0.0 <= params[key] <= 1.0)
                for key in ('Enabled2', 'Enabled3'):
                    self.assertIn(params[key], (0, 1))
                if preset.get('animation') is not None:
                    self.assertIn(preset['animation'], cs.ANIMATION_LABELS)

    def test_all_animation_expressions_evaluate_cleanly(self):
        for anim in cs.ANIMATION_LABELS:
            for fps in (24, 25, 30, 50, 60):
                for start, end in ((0, 1), (0, 10), (100, 190)):
                    with self.subTest(anim=anim, fps=fps, start=start, end=end):
                        exprs = cs.build_animation_expressions(
                            anim, timeline_fps=fps, base_size=0.07,
                            base_center=(0.5, 0.2), has_outline=True,
                            has_shadow=True, base_shadow_opacity=0.6,
                            base_char_spacing=1.0,
                        )
                        self.assertTrue(exprs)
                        for field, expr in exprs.items():
                            for frame in (start, (start + end) / 2, end):
                                val = eval_fusion_expr(expr, frame, start, end)
                                if isinstance(val, tuple):
                                    self.assertTrue(all(math.isfinite(v) for v in val))
                                else:
                                    self.assertTrue(math.isfinite(val))

    def test_animation_key_motion_curves(self):
        # Pop In: starts smaller than base, peaks above base, settles at base
        pop = cs.build_animation_expressions('pop', timeline_fps=30, base_size=0.10, has_outline=True, has_shadow=True)
        self.assertLess(eval_fusion_expr(pop['Size'], 0, 0, 60), 0.08)
        self.assertGreater(max(eval_fusion_expr(pop['Size'], f, 0, 60) for f in range(0, 15)), 0.10)
        self.assertAlmostEqual(eval_fusion_expr(pop['Size'], 30, 0, 60), 0.10, places=5)
        self.assertIn('Opacity2', pop)
        self.assertIn('Opacity3', pop)

        # Fade In/Out: 0 at start, 1 at middle, 0 at end
        fade = cs.build_animation_expressions('fade', timeline_fps=30, base_size=0.06, has_outline=True)
        self.assertAlmostEqual(eval_fusion_expr(fade['Opacity1'], 0, 0, 60), 0.0, places=5)
        self.assertAlmostEqual(eval_fusion_expr(fade['Opacity1'], 30, 0, 60), 1.0, places=5)
        self.assertAlmostEqual(eval_fusion_expr(fade['Opacity1'], 60, 0, 60), 0.0, places=5)

        # Typewriter: 0 at start, reaches 1 before clip end
        tw = cs.build_animation_expressions('typewriter', timeline_fps=30)
        self.assertAlmostEqual(eval_fusion_expr(tw['End'], 0, 0, 60), 0.0, places=5)
        self.assertAlmostEqual(eval_fusion_expr(tw['End'], 60, 0, 60), 1.0, places=5)

        # Slide Up: preserves custom base center (0.5, 0.2)
        su = cs.build_animation_expressions('slide_up', timeline_fps=30, base_center=(0.5, 0.2))
        sx, sy = eval_fusion_expr(su['Center'], 0, 0, 60)
        ex, ey = eval_fusion_expr(su['Center'], 30, 0, 60)
        self.assertAlmostEqual(sx, 0.5, places=5)
        self.assertLess(sy, 0.2)
        self.assertAlmostEqual(ex, 0.5, places=5)
        self.assertAlmostEqual(ey, 0.2, places=5)

        # Focus Pull: blurry at start, sharp (0) after entry
        fp = cs.build_animation_expressions('focus_pull', timeline_fps=30)
        self.assertGreater(eval_fusion_expr(fp['SoftnessX1'], 0, 0, 60), 5.0)
        self.assertAlmostEqual(eval_fusion_expr(fp['SoftnessX1'], 30, 0, 60), 0.0, places=5)

        # Unknown animation rejected
        with self.assertRaises(ValueError):
            cs.build_animation_expressions('unknown_fx')

    def test_load_presets_merges_and_ignores_invalid_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            custom = Path(tmp) / 'presets.json'
            custom.write_text('{invalid json', encoding='utf-8')
            self.assertEqual(len(cs.load_presets(custom)), len(cs.BUILTIN_PRESETS))

            custom.write_text(json.dumps([
                {'name': 'Clean White', 'description': 'Custom override', 'fill': '#EEEEEE', 'animation': 'pop', 'params': {'Size': 0.08}},
                {'name': 'My Brand', 'description': 'Brand style', 'fill': '#123456', 'animation': 'bad_anim', 'params': {'Red1': 0.1}},
                {'name': '', 'params': {}},
                'not-a-dict',
            ]), encoding='utf-8')
            loaded = cs.load_presets(custom)
            self.assertEqual(len(loaded), len(cs.BUILTIN_PRESETS) + 1)
            by_name = {p['name']: p for p in loaded}
            self.assertEqual(by_name['Clean White']['params'], {'Size': 0.08})
            self.assertEqual(by_name['Clean White']['animation'], 'pop')
            self.assertIsNone(by_name['My Brand']['animation'])

    def test_repo_presets_json_loads_cleanly(self):
        repo_presets = Path(cs.__file__).parent / 'presets.json'
        self.assertTrue(repo_presets.is_file())
        data = json.loads(repo_presets.read_text(encoding='utf-8'))
        self.assertEqual(len(data), len(cs.BUILTIN_PRESETS) - 1)
        loaded = cs.load_presets(repo_presets)
        self.assertEqual(len(loaded), len(cs.BUILTIN_PRESETS))

    def test_preset_preview_html_escapes_content(self):
        empty = cs.preset_preview_html(cs.BUILTIN_PRESETS[0])
        self.assertIn('saját stílusát', empty)
        sample = {
            'name': '<Script> & Co',
            'description': 'A "quoted" <desc>',
            'fill': '#FFFFFF',
            'outline': '#000000',
            'animation': 'pop',
            'params': {'Enabled3': 1},
        }
        rendered = cs.preset_preview_html(sample)
        self.assertNotIn('<Script>', rendered)
        self.assertIn('&lt;Script&gt; &amp; Co', rendered)
        self.assertIn('Árnyék: be', rendered)
        self.assertIn('Pop In', rendered)

    def test_read_center_formats(self):
        for raw, expected in (
            ({1: 0.4, 2: 0.2}, (0.4, 0.2)),
            ([0.3, 0.7], (0.3, 0.7)),
            (None, (0.5, 0.5)),
            ({1: float('nan'), 2: 0.2}, (0.5, 0.5)),
        ):
            node = Mock(GetInput=Mock(return_value=raw))
            self.assertEqual(cs.read_center(node), expected)

    def test_generate_applies_animated_preset_and_rolls_back_on_error(self):
        r, p, s, t, pool, clip, node, caps = test_caption_studio.CaptionsTest().setup_api()
        preset = next(x for x in cs.BUILTIN_PRESETS if x['animation'] == 'tilt_pop')
        params = preset['params']
        node.SetInput.return_value = None
        node.GetInput.side_effect = lambda key: dict(params, StyledText=caps[0]['text'], Font='Arial').get(key)
        for field in ('Size', 'AngleZ', 'Opacity1', 'Opacity2', 'Opacity3'):
            setattr(node, field, Mock(SetExpression=Mock(return_value=True)))
        cs.generate(r, s, 1, caps, Mock(GetClipProperty=Mock(return_value=50)), style=params, animation='tilt_pop')
        node.SetInput.assert_any_call('LayoutRotation', 1)
        node.Size.SetExpression.assert_called_once()
        node.AngleZ.SetExpression.assert_called_once()
        node.Opacity1.SetExpression.assert_called_once()
        t.DeleteClips.assert_not_called()

        # Roll back if SetExpression fails
        r, p, s, t, pool, clip, node, caps = test_caption_studio.CaptionsTest().setup_api()
        node.SetInput.return_value = None
        node.GetInput.side_effect = lambda key: dict(params, StyledText=caps[0]['text'], Font='Arial').get(key)
        node.Size = Mock(SetExpression=Mock(return_value=False))
        with self.assertRaisesRegex(RuntimeError, 'animáció'):
            cs.generate(r, s, 1, caps, Mock(GetClipProperty=Mock(return_value=50)), style=params, animation='pop')
        t.DeleteClips.assert_called_once_with([clip], False)
        t.DeleteTrack.assert_called_once_with('video', 3)


if __name__ == '__main__':
    unittest.main()
