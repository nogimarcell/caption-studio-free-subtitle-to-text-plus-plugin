import unittest
from unittest.mock import Mock
import CaptionStudio as cs
import test_caption_studio


class ColorTest(unittest.TestCase):
    setUp = test_caption_studio.CaptionsTest.setUp

    def test_hex_values(self):
        self.assertEqual(cs.color_style(' #aDd8e6 '), dict(Red1=173/255, Green1=216/255, Blue1=230/255))
        self.assertEqual(cs.color_style('000000'), dict(Red1=0, Green1=0, Blue1=0))
        self.assertEqual(cs.color_style('#FFFFFF'), dict(Red1=1, Green1=1, Blue1=1))

    def test_invalid_hex(self):
        for value in ('', '#abc', '##ADD8E6', '#GG0000', '1234567', 'AD D8E6'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                cs.color_style(value)

    def test_color_write_readback_and_rollback(self):
        for bad in (None, 'wrong', float('nan'), float('inf'), 0.0):
            with self.subTest(readback=bad):
                r,p,s,t,pool,clip,node,caps = test_caption_studio.CaptionsTest().setup_api()
                color = cs.color_style('#ADD8E6')
                node.GetInput.side_effect = lambda key: caps[0]['text'] if key == 'StyledText' else ('Arial' if key == 'Font' else bad)
                with self.assertRaisesRegex(RuntimeError, 'szín'):
                    cs.generate(r,s,1,caps,Mock(GetClipProperty=Mock(return_value=50)),style=color)
                t.DeleteClips.assert_called_once_with([clip], False)
                t.DeleteTrack.assert_called_once_with('video', 3)
                t.SetTrackEnable.assert_called_with('subtitle', 1, True)

    def test_successful_color_preserves_other_inputs(self):
        r,p,s,t,pool,clip,node,caps = test_caption_studio.CaptionsTest().setup_api()
        color = cs.color_style('#ADD8E6')
        node.SetInput.return_value = None
        node.GetInput.side_effect = lambda key: dict(color, StyledText=caps[0]['text'], Font='Arial').get(key)
        cs.generate(r,s,1,caps,Mock(GetClipProperty=Mock(return_value=50)),style=color)
        self.assertEqual([c.args[0] for c in node.SetInput.call_args_list], ['StyledText','Red1','Green1','Blue1'])
        node.ConnectInput.assert_not_called()

    def test_notes_do_not_claim_uniform_color_for_effects(self):
        for name in ('SC-35-Highlight Line','SC-9-Neon'):
            self.assertIn('nem lesz egységes', cs.color_note(name))
        self.assertIn('nincs képpel ellenőrizve', cs.color_note('Custom'))

    def test_hidden_styles_cannot_be_imported(self):
        pool = Mock()
        for name in ('SC-52-Random Angle Pop','SC-6-Fire'):
            with self.assertRaises(ValueError):
                cs.import_style(pool, name + '.drb')
        pool.ImportFolderFromFile.assert_not_called()
