"""Use the face environment to run the compositor tests."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
try:
    import numpy as np
    from engine.jaw import (JawTrack, trajectory, _clear_chin, patch_origins,
                            plate_start, _chin_edge, refine_chin)
except ModuleNotFoundError as exc:
    if exc.name not in ('cv2', 'numpy', 'scipy'):
        raise
    raise unittest.SkipTest('Face dependencies unavailable') from exc


class JawTest(unittest.TestCase):
    def test_portrait_mask_covers_all_edited_frames_with_a_stationary_feather(self):
        engine=Path(__file__).resolve().parents[1]/'engine'
        with patch.object(sys,'path',[str(engine),*sys.path]):
            from sequence import portrait_alpha

        frames=np.zeros((2,128,160),dtype=bool)
        frames[0,40:60,60:80]=True
        frames[1,52:72,65:85]=True
        region=frames.any(axis=0)
        alpha=portrait_alpha(region)
        self.assertEqual(alpha.dtype,np.uint8)
        self.assertTrue(np.all(alpha[frames[0] | frames[1]]==255))
        self.assertEqual(alpha[50,56],255)
        self.assertTrue(0 < alpha[50,48] < 255)
        self.assertEqual(alpha[50,38],0)
        self.assertFalse(alpha[[0,-1],:].any() or alpha[:,[0,-1]].any())

    def test_pick_one_contiguous_shot(self):
        self.assertEqual(plate_start([0,0,0,4,1,-1,1],[1,0,1,1,1,1,1],3),4)
        self.assertEqual(plate_start([0,0,0,0],[1,1,1,1],2),0)
        self.assertEqual(plate_start([2,1,0],[1,1,1],3),0)
        for bad in ([0,np.nan], [1], [[1],[1]]):
            with self.assertRaises(ValueError):
                plate_start(bad,[1,1],2)

    def test_shake_vs_pose(self):
        lip = np.zeros(48)
        shake = np.tile([-4., 4.], 24)
        out = trajectory(np.diff(shake, prepend=shake[0]), np.ones(48,bool), lip)
        self.assertLess(np.max(np.abs(np.diff(shake+out))), .3)
        np.testing.assert_allclose(trajectory(lip, np.ones(48,bool), lip), 0)
        np.testing.assert_allclose(trajectory(shake, np.zeros(48,bool), lip), 0)

    def test_saturation_does_not_create_a_single_frame_bounce(self):
        path = np.zeros(61)
        path[30] = 15
        delta = trajectory(np.diff(path, prepend=0), np.ones(61,bool), np.zeros(61))
        self.assertLessEqual(np.max(np.abs(delta)), 9.)
        self.assertLess(np.max(np.abs(np.diff(path+delta, n=2))), 6.)
        np.testing.assert_allclose(delta,delta[::-1],atol=1e-6)

    def test_no_change_outside_chin(self):
        q = np.zeros((2,468,2))
        t = JawTrack(q, 0, [0,1])
        t.centers[:] = [96,150]
        t.offset = [6,0]
        im = np.random.default_rng(3).integers(0,256,(240,200,3),dtype=np.uint8)
        matrix = np.eye(2,3,dtype='f')
        out, mask = t.apply(im,matrix,0)
        self.assertTrue(mask.any())
        self.assertFalse(mask[:96].any() or mask[170:].any())
        np.testing.assert_array_equal(im[~mask], out[~mask])
        unchanged, empty = t.apply(im,matrix,1)
        np.testing.assert_array_equal(unchanged, im)
        self.assertFalse(empty.any())
        self.assertFalse(np.shares_memory(unchanged,im))
        unchanged[50,50] ^= 255
        self.assertFalse(np.array_equal(unchanged[50,50], im[50,50]))

    def test_lose_tracking_without_pulling_next_shot(self):
        q = np.zeros((32,468,2))
        q[14] = np.nan
        q[15:] = .2
        pos = patch_origins(q)
        self.assertTrue(np.isnan(pos[14]).all())
        np.testing.assert_allclose(pos[:14], patch_origins(q[:14]))
        np.testing.assert_allclose(pos[15:], patch_origins(q[15:]))
        out = trajectory(np.r_[np.ones(14)*3, 10, np.zeros(17)],
                         np.isfinite(pos[:,0]), np.zeros(32))
        np.testing.assert_allclose(out[14:], 0)

    def test_crossing_collar(self):
        grey = np.full((274,300), 136, np.uint8)
        self.assertTrue(_clear_chin(grey,[150,220]))
        grey[226:,90:210] = 44
        self.assertFalse(_clear_chin(grey,[150,220]))
        self.assertFalse(_clear_chin(grey,[20,20]))

    def test_residual_does_not_move_lip_or_expand_coarse_mask_above_chin(self):
        t = JawTrack(np.zeros((2,468,2)), 0, [0,1])
        t.centers[:] = [96,150]
        t.offset = np.array([.04, 2.])
        image = np.random.default_rng(7).integers(0,256,(240,200,3),dtype=np.uint8)
        for i in range(2):
            matrix = np.eye(2,3,dtype='f')
            base,_ = t.apply(image,matrix,i)
            t.fine[i] = -.6
            out,_ = t.apply(image,matrix,i)
            np.testing.assert_array_equal(base[:113],out[:113])
            np.testing.assert_array_equal(base[170:],out[170:])
            self.assertTrue(np.any(out[135:160]!=base[135:160]))

    def test_unsupported_contour_leaves_original_correction(self):
        t = JawTrack(np.zeros((8,468,2)), 0, [0]*8)
        t.valid = [True]*7+[False]
        self.assertFalse(refine_chin(t,[None]*8,None,None,None).any())
        gray = np.full((165,200),110,np.uint8)
        self.assertIsNone(_chin_edge(gray,[100,128]))
        self.assertIsNone(_chin_edge(gray,[10,162]))
        yy,xx=np.indices(gray.shape)
        gray[yy >= 134-.009*(xx-100)**2] = 180
        y,confidence = _chin_edge(gray,[100,128])
        self.assertLess(abs(y-134),1)
        self.assertGreater(confidence,35)

    def test_taper_backs_off_before_contact(self):
        t = JawTrack(np.zeros((24,468,2)), 0, list(range(24)))
        t.vel = np.zeros(24)
        t.valid = np.ones(24,bool)
        t.room = [True]*12 + [False]*12
        t.solve()
        self.assertEqual(t.reach[6],43)
        self.assertTrue(np.all(t.reach[11:]==20))
        self.assertLessEqual(np.abs(np.diff(t.reach)).max(),4.61)


class SpliceCostTest(unittest.TestCase):
    def setUp(self):
        engine = Path(__file__).resolve().parents[1] / 'engine'
        with patch.object(sys, 'path', [str(engine), *sys.path]):
            from sequence import splice_cost
        self.splice_cost = splice_cost

    def test_mouth_changes_cost_at_a_cut_but_not_on_contiguous_frames(self):
        spans = np.r_[3:31, 34]
        points = np.zeros((35, 468, 2))
        patches = np.full((len(spans), 120, 192, 3), 120, np.uint8)
        signal = np.sin(np.arange(len(spans)) * .4)
        signal[-2:] = (0, 5)
        for feature in ('texture', 17, 61, 291):
            with self.subTest(feature=feature):
                q, frames = points.copy(), patches.copy()
                if feature == 'texture':
                    frames[:, 54:66, 60:104] = (120 - 18*signal[:, None, None, None]).astype(np.uint8)
                else:
                    q[spans, feature, 1] = signal / 200
                costs = self.splice_cost(q, spans, frames)
                self.assertEqual(costs.shape, (len(spans), len(spans)))
                self.assertTrue(np.isfinite(costs).all())
                self.assertTrue((costs >= 0).all())
                adjacent = np.flatnonzero(np.diff(spans) == 1)
                np.testing.assert_array_equal(costs[adjacent, adjacent+1], 0)
                self.assertGreater(costs[-2, -1], costs[0, -2])

    def test_too_few_contiguous_frame_pairs_cannot_calibrate(self):
        spans = np.r_[0:24, 30:50:2]
        patches = np.zeros((len(spans), 120, 192, 3), np.uint8)
        points = np.zeros((spans[-1]+1, 468, 2))
        self.assertIsNone(self.splice_cost(points, spans, patches))


class CoupledJawTest(unittest.TestCase):
    @staticmethod
    def fixture(plate_motion, donor_motion):
        count = len(plate_motion)
        start = 3
        donors = np.arange(start+count, start+2*count)
        points = np.zeros((start+2*count, 468, 2))
        movement = np.r_[np.zeros(start), plate_motion, donor_motion] / 200
        points[:, [13, 14, 17], 1] = movement[:, None] + [.56, .58, .64]
        points[:, 152, 1] = .9
        return points, start, donors

    @staticmethod
    def solve(track, jaw_motion, valid=None):
        track.vel = np.diff(jaw_motion, prepend=jaw_motion[0])
        track.valid = np.ones(len(jaw_motion), bool) if valid is None else valid
        track.room = np.ones(len(jaw_motion), bool)
        return track.solve()

    def test_lower_lip_tracks_the_rendered_position_with_a_constant_gap(self):
        points, start, donors = self.fixture(np.zeros(8), np.linspace(-5, 5, 8))
        origins = patch_origins(points)
        expected = 200*points[donors, 17, 1] + origins[donors, 1] - origins[start:start+len(donors), 1]
        track = JawTrack(points, start, donors, coupled=True)
        legacy = JawTrack(points, start, donors)
        np.testing.assert_allclose(points[donors, 14, 1] - points[donors, 13, 1], .02)
        np.testing.assert_allclose(track.lip, expected)
        self.assertGreater(np.ptp(track.lip), 0)
        self.assertFalse(np.allclose(track.lip, legacy.lip))
        np.testing.assert_allclose(legacy.lip, 200*(points[donors, 17, 1] - points[donors, 0, 1]))

    def test_calibrated_motion_follows_the_donor_interior(self):
        phase = 2*np.pi*np.arange(84)/14
        natural_lip = 5*np.sin(phase)
        donor_lip = 5*np.cos(phase)
        natural_gain = .7
        observed_jaw = natural_gain * natural_lip
        points, start, donors = self.fixture(natural_lip, donor_lip)
        coupled = JawTrack(points, start, donors, coupled=True)
        legacy = JawTrack(points, start, donors)
        calibrated = self.solve(coupled, observed_jaw)
        baseline = self.solve(legacy, observed_jaw)
        self.assertAlmostEqual(calibrated['jaw_gain'], natural_gain, delta=.06)
        interior = slice(14, -14)
        desired = natural_gain * coupled.lip[interior]
        desired -= desired.mean()
        final = (observed_jaw + calibrated['jaw_offset'])[interior]
        final -= final.mean()
        old = (observed_jaw + baseline['jaw_offset'])[interior]
        old -= old.mean()
        self.assertGreater(final @ desired, .5 * (desired @ desired))
        self.assertLess(np.linalg.norm(final-desired), np.linalg.norm(old-desired))
        self.assertLessEqual(np.max(np.abs(calibrated['jaw_offset'])), 9)

    def test_flat_calibration_and_failed_tracking_keep_the_warp_bounded(self):
        resting = np.zeros(48)
        points, start, donors = self.fixture(resting, resting)
        still = self.solve(JawTrack(points, start, donors, coupled=True), resting)
        np.testing.assert_allclose(still['jaw_offset'], 0)

        force = 26*np.sin(np.arange(len(resting))*.9)
        points, start, donors = self.fixture(resting, force)
        track = JawTrack(points, start, donors, coupled=True)
        valid = np.ones(len(resting), bool)
        valid[24] = False
        limited = self.solve(track, resting, valid)
        self.assertTrue(np.isfinite(limited['jaw_offset']).all())
        self.assertEqual(limited['jaw_offset'][24], 0)
        self.assertLessEqual(np.max(np.abs(limited['jaw_offset'])), 9)

    def textured_track(self, donor_motion, valid=None, clear=True):
        resting = np.zeros(len(donor_motion))
        points, start, donors = self.fixture(resting, donor_motion)
        points[:, [13, 14, 17], 1] -= .30
        track = JawTrack(points, start, donors, coupled=True)
        track.vel = resting
        track.valid = np.ones(len(resting), bool) if valid is None else valid
        track.room = np.full(len(resting), clear, bool)
        return track

    def test_patches_add_the_measured_texture_motion_to_the_geometric_track(self):
        import cv2

        phase = np.arange(60) * .5
        track = self.textured_track(4*np.sin(phase))
        texture = np.random.default_rng(6).integers(75, 200, (116, 192), dtype=np.uint8)
        texture = cv2.GaussianBlur(texture, (5, 5), .85)
        patch = cv2.cvtColor(texture, cv2.COLOR_GRAY2BGR)
        source = np.repeat(patch[None], len(phase), axis=0)
        extra = 1.2*np.cos(phase)
        visible = track.lip + extra
        selected = np.array([
            cv2.warpAffine(patch, np.array([[1, 0, 0], [0, 1, dy]], np.float32),
                           (192, 116), borderMode=cv2.BORDER_REFLECT)
            for dy in visible-visible[0]
        ])
        geometric = self.textured_track(4*np.sin(phase)).solve()['jaw_skin']
        measured = track.solve(source, selected)['jaw_skin']
        interior = slice(9, -9)
        self.assertGreater(np.std((measured-geometric)[interior]), .05)
        self.assertGreater(np.corrcoef((measured-geometric)[interior], extra[interior])[0, 1], .5)

    def test_textureless_patches_fall_back_without_moving_a_failed_frame(self):
        signal = 5*np.sin(np.arange(48)*.5)
        valid = np.ones(len(signal), bool)
        valid[24] = False
        patches = np.full((len(signal), 116, 192, 3), 130, np.uint8)
        geometric = self.textured_track(signal, valid).solve()['jaw_skin']
        track = self.textured_track(signal, valid)
        recovered = track.solve(patches, patches)['jaw_skin']
        np.testing.assert_allclose(recovered, geometric, atol=1e-8)
        self.assertEqual(recovered[24], 0)
        self.assertTrue(np.any(abs(recovered[:20]) > .1))
        frame = np.full((240, 200, 3), 130, np.uint8)
        out, mask = track.apply(frame, np.eye(2, 3, dtype=np.float32), 24)
        self.assertFalse(mask.any())
        np.testing.assert_array_equal(out, frame)

    def test_saturated_skin_warp_keeps_the_collar_and_outer_pixels_unchanged(self):
        signal = 35*np.sin(np.arange(44)*.83)
        track = self.textured_track(signal, clear=False)
        track.centers[:] = [96, 150]
        patches = np.full((len(signal), 116, 192, 3), 130, np.uint8)
        solved = track.solve(patches, patches)
        displacement, skin = solved['jaw_offset'], solved['jaw_skin']
        self.assertLessEqual(np.max(abs(displacement)), 9.000001)
        self.assertLessEqual(np.max(abs(skin)), 9.000001)
        self.assertLessEqual(np.max(abs(skin-displacement)), 5.000001)
        self.assertGreater(np.max(abs(displacement)), 8.)
        self.assertTrue(np.all(track.reach == 20.))
        frame = np.random.default_rng(13).integers(60, 210, (240, 200, 3), dtype=np.uint8)
        frame[170:] = [42, 60, 100]
        frame[174:178] = [210, 220, 232]
        i = int(np.argmax(abs(displacement)))
        out, mask = track.apply(frame, np.eye(2, 3, dtype=np.float32), i)
        self.assertTrue(np.any(out[mask] != frame[mask]))
        self.assertFalse(mask[:82].any() or mask[170:].any() or mask[:, :10].any() or mask[:, 182:].any())
        np.testing.assert_array_equal(out[~mask], frame[~mask])

    def test_skin_budget_targets_only_sustained_unprotected_overload(self):
        engine = Path(__file__).resolve().parents[1] / 'engine'
        with patch.object(sys, 'path', [str(engine), *sys.path]):
            from sequence import skin_budget

        lip_y = np.array([80., 110.])
        filmed = np.full(30, lip_y[0])
        selected = np.zeros(30, dtype=int)
        cues = np.zeros(30)
        self.assertIsNone(skin_budget(lip_y, filmed, selected, cues))
        selected[12] = 1
        self.assertIsNone(skin_budget(lip_y, filmed, selected, cues))

        selected[12:15] = 1
        penalty = skin_budget(lip_y, filmed, selected, cues)
        self.assertEqual(penalty.shape, (30, 2))
        self.assertTrue((penalty[12:15, 1] > penalty[12:15, 0]).all())
        np.testing.assert_array_equal(penalty[[0, 29]], 0)

        cues[12] = 1
        protected = skin_budget(lip_y, filmed, selected, cues)
        np.testing.assert_array_equal(protected[12], 0)
        self.assertTrue((protected[13:15, 1] > 0).all())
        cues[:] = 0
        cues[13] = 1
        self.assertIsNone(skin_budget(lip_y, filmed, selected, cues))

    def test_steady_vowels_requires_an_aligned_five_frame_window_without_contact(self):
        engine = Path(__file__).resolve().parents[1] / 'engine'
        with patch.object(sys, 'path', [str(engine), *sys.path]):
            from sequence import steady_vowels

        target = np.array([.02, .10, .102, .101, .103, .10, .04])
        cues = np.zeros(len(target))
        np.testing.assert_array_equal(steady_vowels(target, cues, aligned=True),
                                      [False, False, False, True, False, False, False])
        self.assertFalse(steady_vowels(target, cues, aligned=False).any())
        self.assertFalse(steady_vowels(target[1:5], cues[1:5], aligned=True).any())
        cues[5] = 1
        self.assertFalse(steady_vowels(target, cues, aligned=True).any())

    def test_guard_head_turn_extends_only_one_eligible_contiguous_frame(self):
        engine = Path(__file__).resolve().parents[1] / 'engine'
        with patch.object(sys, 'path', [str(engine), *sys.path]):
            from sequence import guard_head_turn

        start, cut, count = 4, 11, 24
        selected = np.r_[2:13, 24:37]
        matrices = np.repeat(np.eye(2, 3, dtype=np.float32)[None], start+count, axis=0)
        still = matrices.copy()
        matrices[start+cut:, 0, 2] = -12
        atlas = dict(spans=np.arange(100, 160), q=np.zeros((start+count, 468, 2)), M=matrices)
        target = np.full(count, .03)
        cues = np.zeros(count)
        gaps = np.full(60, .03)
        cost = np.zeros((60, 60))
        next_photo = selected[cut-1]+1
        gaps[next_photo] = .034
        expected = selected.copy()
        expected[cut] = next_photo
        np.testing.assert_array_equal(guard_head_turn(selected, target, cues, atlas, start, gaps, cost), expected)
        np.testing.assert_array_equal(selected, np.r_[2:13, 24:37])

        cues[cut-3] = 1
        np.testing.assert_array_equal(guard_head_turn(selected, target, cues, atlas, start, gaps, cost), selected)
        cues[:] = 0
        wide_gaps = gaps.copy()
        wide_gaps[next_photo] = .037
        np.testing.assert_array_equal(guard_head_turn(selected, target, cues, atlas, start, wide_gaps, cost), selected)
        broken_run = selected.copy()
        broken_run[cut+1] += 1
        np.testing.assert_array_equal(guard_head_turn(broken_run, target, cues, atlas, start, gaps, cost), broken_run)
        np.testing.assert_array_equal(guard_head_turn(selected, target, cues, dict(atlas, M=still), start, gaps, cost), selected)
        short = slice(cut-3, cut+4)
        short_result = guard_head_turn(selected[short], target[short], cues[short], atlas, start+cut-3, gaps, cost)
        np.testing.assert_array_equal(short_result, selected[short])

    def test_register_splices_moves_only_an_isolated_and_agreed_cut(self):
        engine = Path(__file__).resolve().parents[1] / 'engine'
        with patch.object(sys, 'path', [str(engine), *sys.path]):
            from sequence import register_splices

        count, cut = 17, 8
        texture = np.random.default_rng(23).integers(32, 224, (116, 192, 3), dtype=np.uint8)
        photos = np.repeat(texture[None], count, axis=0)
        empty = np.zeros(count, bool)
        units = empty.copy()
        units[cut] = True
        for displacement in (-1, 1):
            with self.subTest(displacement=displacement):
                photos[cut] = np.roll(texture, displacement, axis=1)
                expected = np.zeros(count, dtype=np.int8)
                expected[cut] = -displacement
                np.testing.assert_array_equal(register_splices(photos, units, empty, empty), expected)

        close_units, cues, rest = units.copy(), empty.copy(), empty.copy()
        close_units[cut+1] = True
        cues[cut-1] = True
        rest[cut+2] = True
        for name, active_units, active_cues, active_rest in (
            ('continuous', empty, empty, empty),
            ('neighbouring cut', close_units, empty, empty),
            ('contact', units, cues, empty),
            ('pause', units, empty, rest),
        ):
            with self.subTest(name=name):
                np.testing.assert_array_equal(register_splices(photos, active_units, active_cues, active_rest), 0)

        photos[cut+1] = np.roll(texture, 2, axis=1)
        np.testing.assert_array_equal(register_splices(photos, units, empty, empty), 0)
