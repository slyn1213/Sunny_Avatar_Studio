"""Unit tests for v0.2.0 GNM-Rigged 3DGS engine integration and privacy boundaries."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine.gnm3dgs.seamless import pingpong_indices, fill_solid_silhouette
from engine.gnm3dgs.pipeline import build_parser, apply_silence_lip_closure, select_closed_rest_expr

REPO_ROOT = Path(__file__).resolve().parent.parent


class GNM3DGSTest(unittest.TestCase):
    def test_pingpong_indices_short_and_long(self):
        short = pingpong_indices(10, 5)
        self.assertEqual(short.tolist(), [0, 1, 2, 3, 4])

        exact = pingpong_indices(4, 4)
        self.assertEqual(exact.tolist(), [0, 1, 2, 3])

        long_seq = pingpong_indices(4, 10)
        self.assertEqual(long_seq.tolist(), [0, 1, 2, 3, 2, 1, 0, 1, 2, 3])
        for a, b in zip(long_seq[:-1], long_seq[1:]):
            self.assertLessEqual(abs(int(a) - int(b)), 1)

        single = pingpong_indices(1, 5)
        self.assertEqual(single.tolist(), [0, 0, 0, 0, 0])

        with self.assertRaises(ValueError):
            pingpong_indices(0, 5)

    def test_pipeline_cli_parser_accepts_render_flags(self):
        parser = build_parser()
        args = parser.parse_args([
            "render",
            "--audio", "in.wav",
            "--out", "out.mp4",
            "--person-dir", "person",
            "--crop-1080x1040",
            "--fps", "25",
        ])
        self.assertEqual(args.command, "render")
        self.assertTrue(args.crop_1080x1040)
        self.assertEqual(args.fps, 25.0)

    def test_studio_gnm3dgs_diagnostics_opt_in_only(self):
        with tempfile.TemporaryDirectory() as home_tmp:
            if not os.environ.get("SAS_EXPLICIT_HOME"):
                os.environ["SAS_EXPLICIT_HOME"] = home_tmp
            import studio

            with patch.dict(studio.cfg, {}, clear=False):
                studio.cfg.pop("gnm3dgs", None)
                self.assertFalse(studio.gnm3dgs_ready())
                with patch.object(studio, "runtime_checks", return_value={"FFmpeg": True}), \
                        patch.object(studio, "voice_issue", return_value=""), \
                        patch.object(studio, "tensor_present", return_value=True):
                    checks = studio.diagnostics()
                    self.assertNotIn("GNM-3DGS 引擎", checks)

            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                fake_py = root / "python.exe"
                fake_head = root / "gnm_head.npz"
                fake_hubert = root / "hubert"
                fake_hubert.mkdir()
                fake_py.write_bytes(b"py")
                fake_head.write_bytes(b"npz")
                (fake_hubert / "config.json").write_text("{}", encoding="utf-8")

                with patch.dict(
                    studio.cfg,
                    {"gnm3dgs": {"python": str(fake_py), "gnm_head": str(fake_head), "hubert": str(fake_hubert)}},
                    clear=False,
                ), patch.object(studio, "runtime_checks", return_value={"FFmpeg": True}), \
                        patch.object(studio, "voice_issue", return_value=""), \
                        patch.object(studio, "tensor_present", return_value=True), \
                        patch.object(studio, "has_engine", return_value=True):
                    checks = studio.diagnostics()
                    self.assertTrue(checks["GNM-3DGS 引擎"])

    def test_silence_lip_closure_closes_silent_leadin_and_preserves_speech(self):
        import numpy as np
        pred = np.ones((6, 182), dtype=np.float32) * 2.0
        rest = np.zeros((182,), dtype=np.float32)
        rms_db = np.array([-80.0, -50.0, -37.0, -20.0, -18.0, -60.0], dtype=np.float32)
        out = apply_silence_lip_closure(pred, rest, rms_db)
        # Silent lead-in & trailing silence snap cleanly to closed-lip rest pose
        self.assertTrue(np.allclose(out[0], rest))
        self.assertTrue(np.allclose(out[1], rest))
        self.assertTrue(np.allclose(out[5], rest))
        # Voiced speech frames remain untouched
        self.assertTrue(np.allclose(out[3], pred[3]))
        self.assertTrue(np.allclose(out[4], pred[4]))
        # Transition frame is smoothly interpolated between rest and pred
        self.assertTrue(0.5 < float(out[2, 0]) < 1.5)

        # Late cross-frame onset: frame 1 was silent, frame 2 starts silent in first half -> stays closed
        first_half_db = np.array([-80.0, -50.0, -60.0, -20.0, -18.0, -60.0], dtype=np.float32)
        out_onset = apply_silence_lip_closure(pred, rest, rms_db, first_half_db=first_half_db)
        self.assertTrue(np.allclose(out_onset[2], rest))
        self.assertTrue(np.allclose(out_onset[3], pred[3]))

    def test_select_closed_rest_expr_without_precomputed_vertices(self):
        import numpy as np
        with tempfile.TemporaryDirectory() as tmp:
            head_path = Path(tmp) / "gnm_head.npz"
            v_tpl = np.zeros((12285, 3), dtype=np.float32)
            v_tpl[12280, 1] = 0.080
            v_tpl[12282, 1] = 0.078  # +2mm baseline
            exp_b = np.zeros((383, 12285, 3), dtype=np.float32)
            exp_b[200, 12280, 1] = 0.010  # expression[200] opens upper lip
            np.savez(head_path, template_vertex_positions=v_tpl, expression_basis=exp_b)

            expr = np.zeros((4, 383), dtype=np.float32)
            expr[:, 200] = [1.0, 0.8, -0.2, 0.5]  # frame 2 has smallest |gap| = 0.0
            rest = select_closed_rest_expr({"expression": expr}, gnm_head_path=head_path, k_closed=1)
            self.assertAlmostEqual(float(rest[0]), -0.2, places=5)

    def test_fill_solid_silhouette_has_no_xor_holes_on_overlapping_triangles(self):
        import numpy as np
        # Two overlapping triangles (mimicking overlapping lips/teeth/oral-cavity layers)
        uv = np.array([
            [10.0, 10.0], [90.0, 10.0], [50.0, 90.0],
            [20.0, 20.0], [80.0, 20.0], [50.0, 80.0],
        ], dtype=np.float32)
        tris = np.array([[0, 1, 2], [3, 4, 5]], dtype=np.int64)
        mask = fill_solid_silhouette(uv, tris, 100, 100)
        # Interior overlap center must stay solid 255 (cv2.fillPoly would XOR it to 0!)
        self.assertEqual(int(mask[40, 50]), 255)
        self.assertEqual(int(mask[2, 2]), 0)

    def test_no_personal_paths_in_gnm3dgs_package(self):
        pkg_dir = REPO_ROOT / "engine" / "gnm3dgs"
        forbidden = ("C:\\Users\\sunny", "Plan16Source", "DigiSunny_Astra")
        for py_file in pkg_dir.glob("*.py"):
            content = py_file.read_text(encoding="utf-8")
            for token in forbidden:
                self.assertNotIn(token, content, f"Private token {token!r} found in {py_file.name}")

    def test_scale_expression_around_rest(self):
        import numpy as np
        from engine.gnm3dgs.pipeline import scale_expression_around_rest
        rest = np.ones((182,), dtype=np.float32) * 0.5
        pred = np.stack([rest, rest + 1.0], axis=0)
        scaled = scale_expression_around_rest(pred, rest, expr_gain=1.15)
        self.assertTrue(np.allclose(scaled[0], rest, atol=1e-5))
        self.assertTrue(np.allclose(scaled[1], rest + 1.15, atol=1e-5))


if __name__ == "__main__":
    unittest.main()
