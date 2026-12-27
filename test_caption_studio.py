import unittest
from unittest.mock import Mock
from CaptionStudio import split_at, segment_caption, wrap_text, validate, generate

class CaptionsTest(unittest.TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        import CaptionStudio
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        journal = patch.object(CaptionStudio, 'LOG_DIR', Path(tmp.name))
        journal.start()
        self.addCleanup(journal.stop)

    def test_split_preserves_bounds_and_words(self):
        c = dict(start=90000, end=90077, text='Árvíztűrő tükörfúrógép, ez egy próba.')
        a, b = split_at(c, 2)
        self.assertEqual(a['start'], c['start'])
        self.assertEqual(b['end'], c['end'])
        self.assertEqual(a['end'], b['start'])
        self.assertEqual((a['text']+' '+b['text']).split(), c['text'].split())

    def test_segmentation_keeps_range(self):
        c = dict(start=108000, end=108080, text='Ez egy hosszabb magyar felirat a tagolás ellenőrzéséhez.')
        out = segment_caption(c, 20, 3)
        validate(out)
        self.assertEqual(out[0]['start'], c['start'])
        self.assertEqual(out[-1]['end'], c['end'])
        self.assertEqual(' '.join(x['text'] for x in out), c['text'])
        self.assertTrue(all(len(x['text'].split()) <= 3 for x in out))

    def test_short_caption_rejected(self):
        with self.assertRaises(ValueError):
            segment_caption(dict(start=0, end=1, text='egy kettő három'), 5, 1)

    def test_overlap_rejected(self):
        with self.assertRaises(ValueError):
            validate([dict(start=0,end=5,text='egy'), dict(start=4,end=7,text='kettő')])

    def test_explicit_newline_and_long_word(self):
        self.assertEqual(wrap_text('Árvíztűrő\nkét szó', 5), 'Árvíztűrő\nkét\nszó')

    def setup_api(self):
        r, project, source, target, pool, clip, node = [Mock() for _ in range(7)]
        r.GetProjectManager.return_value.GetCurrentProject.return_value = project
        project.GetCurrentTimeline.return_value = source
        source.GetUniqueId.return_value = 'test-timeline'
        source.GetName.return_value = 'Test'
        target = source
        project.IsRenderingInProgress.return_value = False
        target.GetIsTrackEnabled.return_value = True
        target.GetItemListInTrack.return_value = []
        project.GetMediaPool.return_value = pool
        target.GetTrackCount.return_value = 3
        target.GetSettings.return_value = {'timelineFrameRate': 50}
        pool.AppendToTimeline.return_value = [clip]
        clip.GetStart.return_value = 90000
        clip.GetDuration.return_value = 25
        clip.GetFusionCompByIndex.return_value.GetToolList.return_value = {1: node}
        node.GetInputList.return_value = {1: Mock(GetAttrs=Mock(return_value={'INPS_ID': 'StyledText'}), GetConnectedOutput=Mock(return_value=None))}
        node.GetInput.return_value = 'Próba\nfelirat'
        caps = [dict(start=90000, end=90025, text='Próba\nfelirat')]
        return r, project, source, target, pool, clip, node, caps

    def test_generation_position_and_source_untouched(self):
        r, p, s, t, pool, clip, node, caps = self.setup_api()
        template = Mock()
        template.GetClipProperty.return_value = 50
        self.assertIs(generate(r,s,1,caps,template),t)
        info = pool.AppendToTimeline.call_args.args[0][0]
        self.assertEqual((info['startFrame'],info['endFrame'],info['recordFrame'],info['trackIndex']), (0,25,90000,3))
        node.SetInput.assert_called_once_with('StyledText', 'Próba\nfelirat')
        s.DuplicateTimeline.assert_not_called()
        s.AddTrack.assert_called_once_with('video')
        t.SetTrackEnable.assert_called_once_with('subtitle',1,False)

    def test_timing_failure_restores_source(self):
        r, p, s, t, pool, clip, node, caps = self.setup_api()
        clip.GetDuration.return_value = 125
        with self.assertRaises(RuntimeError):
            generate(r,s,1,caps,Mock(GetClipProperty=Mock(return_value=50)))
        t.DeleteClips.assert_called_once_with([clip], False)
        t.DeleteTrack.assert_called_once_with('video', 3)
        t.SetTrackEnable.assert_called_with('subtitle', 1, True)
        s.DuplicateTimeline.assert_not_called()

    def test_wrong_template_restores_source(self):
        r, p, s, t, pool, clip, node, caps = self.setup_api()
        clip.GetFusionCompByIndex.return_value = None
        with self.assertRaises(ValueError):
            generate(r,s,1,caps,Mock(GetClipProperty=Mock(return_value=50)))
        t.DeleteClips.assert_called_once_with([clip], False)
        t.SetTrackEnable.assert_called_with('subtitle', 1, True)

    def test_template_fps_conversion(self):
        r, p, s, t, pool, clip, node, caps = self.setup_api()
        template = Mock(GetClipProperty=Mock(return_value=24))
        generate(r,s,1,caps,template)
        self.assertEqual(pool.AppendToTimeline.call_args.args[0][0]['endFrame'], 12)

    def test_render_in_progress_stops_before_write(self):
        r, p, s, t, pool, clip, node, caps = self.setup_api()
        p.IsRenderingInProgress.return_value = True
        with self.assertRaises(ValueError):
            generate(r,s,1,caps,Mock(GetClipProperty=Mock(return_value=50)))
        s.AddTrack.assert_not_called()

    def test_changed_active_timeline_stops_before_write(self):
        r, p, s, t, pool, clip, node, caps = self.setup_api()
        p.GetCurrentTimeline.return_value = Mock()
        with self.assertRaises(ValueError):
            generate(r,s,1,caps,Mock(GetClipProperty=Mock(return_value=50)))
        s.DuplicateTimeline.assert_not_called()

if __name__ == '__main__':
    unittest.main()
