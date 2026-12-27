import json
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import CaptionStudio as cs


class RecoveryTest(unittest.TestCase):
    def test_restore_without_dialog_and_interrupted_save(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(cs, 'DATA_DIR', Path(tmp)):
            studio = cs.Studio.__new__(cs.Studio)
            tl = Mock()
            tl.GetUniqueId.return_value = 'timeline-one'
            tl.GetTrackCount.return_value = 2
            studio.source, studio.source_track = tl, 2
            studio.current = lambda: tl
            studio.it = {'Track': SimpleNamespace(Value=2), 'Status': SimpleNamespace()}
            studio.refresh = Mock()
            studio.undo = []
            studio.caps = [dict(start=100, end=105, text='első')]
            studio.quick_save()
            path = studio.quick_path(tl, 2)
            studio.caps[0]['text'] = 'második'
            with patch.object(cs.os, 'replace', side_effect=OSError), self.assertRaises(OSError):
                studio.quick_save()
            self.assertEqual(json.loads(path.read_text())['captions'][0]['text'], 'első')
            self.assertEqual(list(path.parent.iterdir()), [path])
            studio.quick_open()
            self.assertEqual(studio.caps[0]['text'], 'első')
            studio.it['Track'].Value = 1
            with self.assertRaises(ValueError):
                studio.quick_open()

    def test_log_failure_does_not_block_native_action(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / 'file'
            file.touch()
            with patch.object(cs, 'LOG_DIR', file):
                self.assertEqual(cs.api_call('test', int, '42'), 42)
                with self.assertRaises(ValueError):
                    cs.api_call('test', int, 'invalid')
