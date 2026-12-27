import sys
import unittest
from unittest.mock import Mock, patch
import CaptionStudio as cs


class WindowTest(unittest.TestCase):
    def test_separate_script_sessions_have_distinct_ui_event_ids(self):
        # Independent script namespaces share Resolve's native UI event registry.
        from pathlib import Path
        source = Path(cs.__file__).read_text().split('# Resolve workflow scripts may run')[0]
        first, second = {}, {}
        exec(compile(source, cs.__file__, 'exec'), first)
        exec(compile(source, cs.__file__, 'exec'), second)
        self.assertNotEqual(first['window_id'](), second['window_id']())

    def app(self):
        app = cs.Studio.__new__(cs.Studio)
        app.running = False
        app.win = Mock()
        app.dispatcher = Mock()
        return app

    def test_closed_window_restarts_own_dispatcher(self):
        app = self.app()
        app.run()
        app.run()
        self.assertEqual(app.dispatcher.RunLoop.call_count, 2)
        self.assertEqual(app.win.Hide.call_count, 2)
        self.assertFalse(app.running)

    def test_active_window_raises_without_nested_loop(self):
        app = self.app()
        app.running = True
        app.run()
        app.win.Raise.assert_called_once()
        app.dispatcher.RunLoop.assert_not_called()

    def test_loop_error_resets_running_flag(self):
        app = self.app()
        app.dispatcher.RunLoop.side_effect = RuntimeError('injected')
        with self.assertRaises(RuntimeError):
            app.run()
        self.assertFalse(app.running)
        app.win.Hide.assert_called_once()

    def test_launch_retains_owner_between_invocations(self):
        app = self.app()
        app.run = Mock()
        with patch.dict(sys.modules), patch.object(cs, 'Studio') as factory:
            sys.modules.pop('_caption_studio_session_v2', None)
            factory.return_value = app
            cs.launch('r', 'f', 'b')
            cs.launch('r', 'f', 'b')
            factory.assert_called_once_with('r', 'f', 'b')
            self.assertEqual(factory.return_value.run.call_count, 2)
