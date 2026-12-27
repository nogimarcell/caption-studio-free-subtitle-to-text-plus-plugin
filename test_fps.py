import math
import unittest
from unittest.mock import Mock
import CaptionStudio as cs
import test_caption_studio


class FrameRateTest(unittest.TestCase):
    setUp = test_caption_studio.CaptionsTest.setUp

    def test_reported_25_to_30_regression(self):
        self.assertEqual(cs.frame_plan(53, 25, 30), (44, 52, 53))
        for length in (52, 53):
            r,p,s,t,pool,clip,node,caps = test_caption_studio.CaptionsTest().setup_api()
            s.GetSettings.return_value = {'timelineFrameRate': 30}
            caps[0].update(start=108017, end=108070)
            clip.GetStart.return_value = 108017
            clip.GetDuration.return_value = length
            cs.generate(r,s,1,caps,Mock(GetClipProperty=Mock(return_value=25)))
            self.assertEqual(pool.AppendToTimeline.call_args.args[0][0]['endFrame'], 44)
            t.DeleteClips.assert_not_called()

    def test_fps_matrix_bounds(self):
        rates = (23.976, 24, 25, 29.97, 30, 50, 59.94, 60)
        for source in rates:
            for target in rates:
                for duration in (1, 2, 3, 7, 11, 53, 75, 101, 1001):
                    with self.subTest(source=source, target=target, duration=duration):
                        try:
                            frames, low, high = cs.frame_plan(duration, source, target)
                        except ValueError:
                            self.assertLess(duration, math.floor(target/source))
                            continue
                        self.assertTrue(1 <= low <= high <= duration)
                        self.assertLessEqual(high-low, 1)
                        self.assertLessEqual(duration-low, math.ceil(target/source))
                        for length in (low, high):
                            cs.verify_frames(Mock(GetStart=Mock(return_value=100), GetDuration=Mock(return_value=length)),100,low,high)

    def test_same_fps_requires_exact_duration(self):
        self.assertEqual(cs.frame_plan(53,30,30), (53,53,53))
        with self.assertRaises(RuntimeError):
            cs.verify_frames(Mock(GetStart=Mock(return_value=100),GetDuration=Mock(return_value=52)),100,53,53)

    def test_bad_readback_rejected(self):
        for start,duration in ((100,54),(100,51),(100,0),(101,52),(100.4,52),(100,52.4),(float('nan'),52),(100,float('inf'))):
            with self.subTest(start=start,duration=duration), self.assertRaises(RuntimeError):
                cs.verify_frames(Mock(GetStart=Mock(return_value=start),GetDuration=Mock(return_value=duration)),100,52,53)

    def test_overrun_rolls_back(self):
        r,p,s,t,pool,clip,node,caps = test_caption_studio.CaptionsTest().setup_api()
        s.GetSettings.return_value = {'timelineFrameRate': 30}
        caps[0]['end'] = caps[0]['start'] + 53
        clip.GetDuration.return_value = 54
        with self.assertRaises(RuntimeError):
            cs.generate(r,s,1,caps,Mock(GetClipProperty=Mock(return_value=25)))
        t.DeleteClips.assert_called_once_with([clip],False)
        t.SetTrackEnable.assert_called_with('subtitle',1,True)

    def test_too_short_caption_rejected_before_any_track(self):
        r,p,s,t,pool,clip,node,caps = test_caption_studio.CaptionsTest().setup_api()
        caps.append(dict(start=90100,end=90101,text='rövid'))
        with self.assertRaises(ValueError):
            cs.generate(r,s,1,caps,Mock(GetClipProperty=Mock(return_value=25)))
        t.AddTrack.assert_not_called()
        pool.AppendToTimeline.assert_not_called()
