import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
import CaptionStudio as cs
import test_caption_studio

class StabilityTest(unittest.TestCase):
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

    def api(self):
        return test_caption_studio.CaptionsTest().setup_api()

    def test_sample_keeps_source_subtitles_visible(self):
        r,p,s,t,pool,clip,node,caps=self.api()
        cs.generate(r,s,1,caps,Mock(GetClipProperty=Mock(return_value=50)),hide_source=False)
        t.SetTrackEnable.assert_not_called()

    def test_void_setinput_succeeds_only_with_matching_readback(self):
        r,p,s,t,pool,clip,node,caps = self.api()
        node.SetInput.return_value = None
        cs.generate(r,s,1,caps,Mock(GetClipProperty=Mock(return_value=50)))
        node.GetInput.return_value = 'wrong'
        with self.assertRaises(RuntimeError):
            cs.generate(r,s,1,caps,Mock(GetClipProperty=Mock(return_value=50)))

    def test_text_modifier_chain_is_preserved(self):
        root, follower, leaf = Mock(), Mock(), Mock()
        root.GetInputList.return_value = {1: Mock(GetAttrs=Mock(return_value={'INPS_ID':'StyledText'}), GetConnectedOutput=Mock(return_value=Mock(GetTool=Mock(return_value=follower))))}
        follower.GetAttrs.return_value = {'TOOLS_Name':'Follower','TOOLS_RegID':'StyledTextFollower'}
        follower.GetInputList.return_value = {1: Mock(GetAttrs=Mock(return_value={'INPS_ID':'Text'}), GetConnectedOutput=Mock(return_value=Mock(GetTool=Mock(return_value=leaf))))}
        leaf.GetAttrs.return_value = {'TOOLS_Name':'Styling','TOOLS_RegID':'StyledTextCLS'}
        leaf.GetInputList.return_value = {1: Mock(GetAttrs=Mock(return_value={'INPS_ID':'Text'}), GetConnectedOutput=Mock(return_value=None))}
        self.assertEqual(cs.text_target(root), (leaf,'Text'))
        root.GetInput.assert_not_called()
        follower.GetInput.assert_not_called()
        root.SetInput.assert_not_called()

    def test_layered_style_shares_one_text_source(self):
        item, comp, primary, instance, leaf = [Mock() for _ in range(5)]
        item.GetFusionCompByIndex.return_value = comp
        comp.GetToolList.return_value = {1: instance, 2: primary}
        for node, name in [(primary, 'Template'), (instance, 'Instance_Template')]:
            node.GetAttrs.return_value = {'TOOLS_Name': name}
            node.GetInputList.return_value = {1: Mock(GetAttrs=Mock(return_value={'INPS_ID': 'StyledText'}))}
        leaf.GetAttrs.return_value = {'TOOLS_Name': 'SharedFollower'}
        with patch.object(cs, 'text_target', return_value=(leaf, 'Text')):
            self.assertIs(cs.text_node(item), primary)
        primary.SetInput.assert_not_called()
        instance.SetInput.assert_not_called()

    def test_odd_duration_never_overruns_source_caption(self):
        r,p,s,t,pool,clip,node,caps=self.api()
        caps[0]['end'] = caps[0]['start'] + 75
        clip.GetDuration.return_value = 74
        cs.generate(r,s,1,caps,Mock(GetClipProperty=Mock(return_value=25)))
        self.assertEqual(pool.AppendToTimeline.call_args.args[0][0]['endFrame'], 37)
        self.assertEqual(caps[0]['end'], 90075)
        clip.GetDuration.return_value = 76
        with self.assertRaises(RuntimeError):
            cs.generate(r,s,1,caps,Mock(GetClipProperty=Mock(return_value=25)))

    def test_gobold_uses_declared_fallback_unless_user_overrides(self):
        r,p,s,t,pool,clip,node,caps=self.api()
        node.GetInput.side_effect = lambda key: 'Gobold' if key == 'Font' else caps[0]['text']
        cs.generate(r,s,1,caps,Mock(GetClipProperty=Mock(return_value=50)))
        node.SetInput.assert_any_call('Font', 'Anton')
        node.SetInput.reset_mock()
        cs.generate(r,s,1,caps,Mock(GetClipProperty=Mock(return_value=50)),style={'Font':'Arial','Style':'Bold'})
        node.SetInput.assert_any_call('Font', 'Arial')
        self.assertNotIn(unittest.mock.call('Font','Anton'),node.SetInput.call_args_list)

    def test_unknown_text_modifier_is_rejected(self):
        root, modifier = Mock(), Mock()
        root.GetInputList.return_value = {1: Mock(GetAttrs=Mock(return_value={'INPS_ID':'StyledText'}), GetConnectedOutput=Mock(return_value=Mock(GetTool=Mock(return_value=modifier))))}
        modifier.GetAttrs.return_value = {'TOOLS_Name':'Custom','TOOLS_RegID':'UnknownModifier'}
        with self.assertRaises(ValueError):
            cs.text_target(root)

    def test_text_discovery_never_evaluates_node_inputs(self):
        r,p,s,t,pool,clip,node,caps = self.api()
        other = Mock()
        other.GetInputList.return_value = {}
        clip.GetFusionCompByIndex.return_value.GetToolList.return_value = {1: other, 2: node}
        self.assertIs(cs.text_node(clip), node)
        node.GetInput.assert_not_called()
        other.GetInput.assert_not_called()

    def test_ambiguous_text_nodes_rejected_without_evaluation(self):
        r,p,s,t,pool,clip,node,caps = self.api()
        second = Mock()
        second.GetInputList.return_value = node.GetInputList.return_value
        clip.GetFusionCompByIndex.return_value.GetToolList.return_value = {1: node, 2: second}
        with self.assertRaises(ValueError):
            cs.text_node(clip)
        node.GetInput.assert_not_called()
        second.GetInput.assert_not_called()

    def test_close_recovers_when_continuation_is_not_delivered(self):
        app = cs.Studio.__new__(cs.Studio)
        app.it = {key: Mock() for key in ('Build','Read','Open','Save','QuickSave','QuickOpen','Templates','Template','Apply','Split','Merge','Delete','Undo','Segment','Wrap','OneOnly','Cancel','Status','Continue')}
        app.dispatcher = Mock()
        app.cancel_requested = False
        def pending():
            yield (0, 1)
            if app.cancel_requested:
                raise cs.Cancelled('cancelled')
            self.fail('No native work should start after cancellation')
        app.job = pending()
        app.close({})
        self.assertIsNone(app.job)
        app.dispatcher.ExitLoop.assert_called_once()
        app.it['Continue'].QueueEvent.assert_not_called()

    def test_cancel_between_clips_rolls_back_without_queue_delivery(self):
        r,p,s,t,pool,clip,node,caps = self.api()
        app = cs.Studio.__new__(cs.Studio)
        app.it = {key: Mock() for key in ('Build','Read','Open','Save','QuickSave','QuickOpen','Templates','Template','Apply','Split','Merge','Delete','Undo','Segment','Wrap','OneOnly','Cancel','Status','Continue')}
        app.cancel_requested = False
        app.job = cs.generate_steps(r,s,1,caps,Mock(GetClipProperty=Mock(return_value=50)),cancelled=lambda:app.cancel_requested)
        next(app.job)
        next(app.job)
        app.cancel({})
        self.assertIsNone(app.job)
        t.DeleteClips.assert_called_once_with([clip],False)

    def test_cancel_before_first_clip_rolls_back_empty_track(self):
        r,p,s,t,pool,clip,node,caps=self.api()
        steps=cs.generate_steps(r,s,1,caps,Mock(GetClipProperty=Mock(return_value=50)),cancelled=lambda:True)
        self.assertEqual(next(steps),(0,1))
        with self.assertRaises(cs.Cancelled):next(steps)
        pool.AppendToTimeline.assert_not_called()
        t.DeleteTrack.assert_called_once_with('video',3)

    def test_cancel_after_clip_rolls_back_owned_clip(self):
        r,p,s,t,pool,clip,node,caps=self.api()
        stop=[False]
        steps=cs.generate_steps(r,s,1,caps,Mock(GetClipProperty=Mock(return_value=50)),cancelled=lambda:stop[0])
        next(steps);next(steps);stop[0]=True
        with self.assertRaises(cs.Cancelled):next(steps)
        t.DeleteClips.assert_called_once_with([clip],False)
        t.SetTrackEnable.assert_called_with('subtitle',1,True)

    def test_injected_api_failures(self):
        for stage in ('comp','tools','read','write'):
            with self.subTest(stage=stage):
                r,p,s,t,pool,clip,node,caps=self.api()
                fn={'comp':clip.GetFusionCompByIndex,'tools':clip.GetFusionCompByIndex.return_value.GetToolList,
                    'read':node.GetInput,'write':node.SetInput}[stage]
                fn.side_effect=RuntimeError('injected failure')
                with self.assertRaises(RuntimeError):
                    cs.generate(r,s,1,caps,Mock(GetClipProperty=Mock(return_value=50)))
                t.DeleteClips.assert_called_once_with([clip],False)
                s.DuplicateTimeline.assert_not_called()

    def test_failed_rollback_is_reported_and_nonempty_track_kept(self):
        r,p,s,t,pool,clip,node,caps=self.api()
        node.SetInput.side_effect=RuntimeError('failed')
        t.DeleteClips.return_value=False
        t.GetItemListInTrack.return_value=[clip]
        with self.assertRaisesRegex(RuntimeError,'Visszavonás'):
            cs.generate(r,s,1,caps,Mock(GetClipProperty=Mock(return_value=50)))
        t.DeleteTrack.assert_not_called()

    def test_nonfinite_fps_is_rejected_before_mutation(self):
        for fps in ('nan','inf','0','-1'):
            r,p,s,t,pool,clip,node,caps=self.api()
            with self.assertRaises(ValueError):
                cs.generate(r,s,1,caps,Mock(GetClipProperty=Mock(return_value=fps)))
            t.AddTrack.assert_not_called()

    def test_call_journal_records_exception(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(cs,'LOG_DIR',Path(tmp)):
            with self.assertRaises(RuntimeError):cs.api_call('test',Mock(side_effect=RuntimeError('fail')))
            events=[json.loads(x)['event'] for x in (Path(tmp)/'api.jsonl').read_text().splitlines()]
            self.assertEqual(events,['start','error'])

    def test_local_previews_do_not_call_resolve(self):
        styles=cs.local_styles()
        if not styles:
            self.skipTest('No local Snap Captions template pack installed.')
        self.assertEqual(len(styles),55)
        for name,path in styles:
            with self.subTest(style=name):
                self.assertTrue(Path(path).with_suffix('.jpg').is_file())
                self.assertIn('<img',cs.preview_html(path))

    def test_large_segmentation_workload(self):
        for i in range(5000):
            cap=dict(start=i*200,end=i*200+180,text='Árvíztűrő tükörfúrógép ez egy hosszabb magyar felirat próba.')
            parts=cs.segment_caption(cap,25,4)
            cs.validate(parts)
            self.assertEqual(parts[-1]['end'],cap['end'])

if __name__=='__main__':unittest.main()
