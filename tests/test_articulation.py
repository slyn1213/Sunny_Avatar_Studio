import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

try:
    import numpy as np
    from engine.articulation import (release_cues, constrain, aligned_cues, release_edges,
                                     replay_cost, opening_edges, photographed_closures, initial_hold,
                                     pause_contact_cost)
except ModuleNotFoundError as exc:
    if exc.name != 'numpy':
        raise
    raise unittest.SkipTest('Face dependencies unavailable') from exc


class ArticulationTest(unittest.TestCase):
    def test_pause_cannot_reopen_verified_bilabial(self):
        pool=np.array([False,True,True])
        cost=np.array([0.,7.,5.])
        pause_contact_cost(cost,pool,1.,.26,4.6)
        self.assertTrue(np.isinf(cost[0]))
        self.assertEqual(np.argmin(cost),2)
        neighbour=np.zeros(3)
        pause_contact_cost(neighbour,pool,.72,.5,4.6)
        np.testing.assert_allclose(neighbour,[2.3,0,0])
        for empty in (None,np.zeros(3,bool)):
            original=np.arange(3,dtype=float)
            pause_contact_cost(original,empty,1.,1.,4.6)
            np.testing.assert_array_equal(original,np.arange(3))

    def test_no_early_teeth_between_silence_and_first_stop(self):
        db = np.array([-50.]*6 + [-37.,-36.,-18.])
        cues = np.zeros(len(db))
        cues[7] = 1
        self.assertEqual(initial_hold(db,cues,6),8)
        self.assertEqual(initial_hold(db,cues*.6,6),0)
        db[6] = -21.
        self.assertEqual(initial_hold(db,cues,6),0)
        self.assertEqual(initial_hold(db,cues,3),0)

    def test_reused_shape_vs_replayed_action(self):
        # Reusing a complete pair after nine frames can make a short loop.
        path = [np.array([i]) for i in [957,958,2,3,4,5,6,7,8,957]]
        back = [np.array([0]) for _ in path[1:]]
        cost = replay_cost(path,back,np.array([958,2,959]))
        np.testing.assert_array_equal(cost, [[18,0,0]])

    def test_recorded_rest_requires_a_real_silent_run(self):
        engine=Path(__file__).resolve().parents[1] / 'engine'
        with patch.object(sys, 'path', [str(engine), *sys.path]):
            try:
                from pauses import recorded_rest
            except ModuleNotFoundError as exc:
                if exc.name not in ('cv2','scipy'):
                    raise
                self.skipTest('Pause selection dependencies unavailable')
        pcm=np.full((10,960),12000,dtype='<i2')
        pcm[5:8]=0
        spans=np.arange(3,9)
        pool=np.ones(6,dtype=bool)
        np.testing.assert_array_equal(recorded_rest(pcm.ravel(),spans,pool),
                                      [False,False,True,True,True,False])
        self.assertIsNone(recorded_rest(pcm[:8].ravel(),spans,pool))
        pool[3]=False
        self.assertIsNone(recorded_rest(pcm.ravel(),spans,pool))

    def test_uncued_pauses_do_not_replay_donor_motion(self):
        engine = Path(__file__).resolve().parents[1] / 'engine'
        with patch.object(sys, 'path', [str(engine), *sys.path]):
            try:
                import pauses
            except ModuleNotFoundError as exc:
                if exc.name not in ('cv2', 'scipy'):
                    raise
                self.skipTest('Pause selection dependencies unavailable')

        def pairs(sequence):
            return set(zip(sequence[:-1], sequence[1:]))

        cases = (
            ('inside a long pause', np.arange(120,140), [(3,15)], 23, slice(3,15), None),
            ('thirteen frame cycle', np.arange(120,155), [(2,33)], 33, slice(2,33), None),
            ('after fixed speech', [20,21,22,*range(123,133)], [(4,9)], 25, slice(4,9), slice(0,4)),
            ('before fixed speech', [*range(120,128),*range(21,26)], [(2,7)], 25, slice(2,7), slice(7,13)),
            ('after a rewritten pause', np.arange(120,142), [(2,7),(8,13)], 25, slice(8,13), slice(2,7)),
        )
        count = 156
        for label, selection, windows, preferred_end, target, other in cases:
            with self.subTest(label=label):
                sel = np.asarray(selection)
                pcm = np.full((len(sel),960), 16000, dtype='<i2')
                for start, end in windows:
                    pcm[start:end] = 0

                # A short run has the best pose, but a less similar run also
                # has closed lips and can fill the gap without looping.
                q = np.zeros((count,292,2))
                q[:,14,1] = .05
                q[:,61,0] = -.2
                q[:,291,0] = .2
                q[20:preferred_end,14,1] = q[50:80,14,1] = q[sel,14,1] = .006
                yp = np.zeros((pauses.BASE+len(sel),2))
                yp[:count,0] = .2
                yp[20:preferred_end,0] = 0
                yp[50:80,0] = .09
                atlas = dict(q=q, yp=yp, spans=np.arange(count))
                audit = dict(release_cues=np.zeros(len(sel)), sim=np.zeros(len(sel)),
                             closure_pool=np.ones(count,bool))
                with patch.object(pauses.sp, 'check_output', return_value=pcm.tobytes()):
                    chosen, audit = pauses.rest('synthetic', sel, audit, atlas, None,
                                                lambda _: np.zeros((count,1)))
                fixed = audit['rest_strength'] == 0
                np.testing.assert_array_equal(chosen[fixed], sel[fixed])
                self.assertTrue(np.all(audit['picked_gap'][audit['rest_strength'] > .85] < .013))
                if other is None:
                    self.assertEqual(len(pairs(chosen[target])), len(chosen[target])-1)
                else:
                    self.assertTrue(pairs(chosen[target]).isdisjoint(pairs(chosen[other])))

    def test_reject_dark_slit_and_visible_incisors(self):
        chips = np.full((64,80,120,3),90,np.uint8)
        chips[:45,54:59,:,2] = 25
        gap = np.full(64,.008)
        teeth = np.zeros(64)
        teeth[61:] = .12
        keep = photographed_closures(chips,gap,teeth)
        np.testing.assert_array_equal(np.flatnonzero(keep), np.arange(45,61))
        self.assertIsNone(photographed_closures(chips[:12],gap[:12],teeth[:12]))

    def test_opening_after_audible_release_only(self):
        energy = np.array([-35,-28,-16,-45,-46,-44,-40,-25,-20,-16])
        cue = np.array([1.,0,0,1.,0,0,1.,1.,0,1.])
        np.testing.assert_array_equal(np.flatnonzero(opening_edges(energy,cue)), [1,2])

    def test_backtrace_rejects_two_frame_loop_on_its_own_path(self):
        paths = [np.array([5, 27, 49]), np.array([50, 6])]
        costs = replay_cost(paths, [np.array([2,0])], np.array([5,49,51]))
        np.testing.assert_array_equal(costs, [[0,24,0],[24,0,0]])

    def test_release_continuity_without_wrap_or_accumulation(self):
        cues = np.array([.6, 0, 1, 0, 0, 0, .5])
        np.testing.assert_allclose(release_edges(cues), [0,.6,1,1,1,0,.5])
        np.testing.assert_array_equal(release_edges(np.array([1.])), [0])
        self.assertEqual(release_edges(np.array([])).size, 0)

    def cues(self, levels, prediction, rate=24000):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'audio.wav'
            tone = np.sin(np.arange(960)*2*np.pi*700/rate)
            with wave.open(str(path),'wb') as f:
                f.setparams((1,2,rate,0,'NONE',''))
                f.writeframes((np.outer(levels,tone)*15000).astype('<i2').tobytes())
            return release_cues(path, np.array(prediction), .5)

    def test_contact_and_release_required(self):
        p = [.2,.3,.4,.82,.35,.1,.1,.1]
        amp = [.3,.2,.03,.01,.5,.6,.4,.1]
        np.testing.assert_array_equal(np.flatnonzero(self.cues(amp,p)), [3])
        self.assertFalse(self.cues([0]*8,p).any())
        self.assertFalse(self.cues([.3]*8,p).any())
        self.assertFalse(self.cues(amp,[.8]*8).any())
        with self.assertRaises(ValueError):
            self.cues(amp,p,16000)
        with self.assertRaises(ValueError):
            self.cues(amp,p[:-1])

    def test_unavailable_shape_and_next_vowel(self):
        target = np.full(5,.04)
        c = np.zeros(5)
        cue = np.array([0.,0.,1.,0.,0.])
        np.testing.assert_array_equal(constrain(target,c,[.03,.06],cue)[0],target)
        gap, contact = constrain(target,c,[.006]*6,cue)
        self.assertAlmostEqual(gap[2],.006)
        self.assertTrue(gap[2]<gap[1]<gap[0])
        self.assertEqual(contact[2],1.)
        np.testing.assert_array_equal(gap[3:],target[3:])

    def test_initials_keep_their_own_clock(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'dry.wav'
            with wave.open(str(path),'wb') as f:
                f.setparams((1,2,24000,0,'NONE',''))
                f.writeframes(bytes(12*1920))
            marks = [dict(ms=[i*40+20,i*40+80],initial=c)
                     for i,c in [(1,'p'),(4,'j'),(7,'b'),(10,'m')]]
            cues = aligned_cues(path,np.zeros(12),marks)
            np.testing.assert_array_equal(np.flatnonzero(cues==1),[0,1,7,10])
            self.assertEqual(cues[4],0)
