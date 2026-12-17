from threading import Event
from unittest import TestCase
from unittest.mock import patch, Mock

from app import components as c


class ComponentsTests(TestCase):
    def test_retry_keeps_completed_downloads(self):
        done = set()
        calls = []

        def item(key):
            def transfer(report, stop):
                calls.append(key)
                if key == "second" and calls.count(key) == 1:
                    raise OSError("offline")
                done.add(key)
            return c.Component(key, key, 10, lambda: key in done, transfer)

        plan = [item("first"), item("second"), item("third")]
        with self.assertRaisesRegex(RuntimeError, "second.*offline"):
            c.install_selected(plan, Event(), Mock())
        c.install_selected(plan, Event(), Mock())
        self.assertEqual(calls, ["first", "second", "second", "third"])

    def test_cancel_between_steps(self):
        stop = Event()
        next_step = Mock()
        with self.assertRaises(c.Cancelled):
            c.install_selected([
                c.Component("a", "a", 0, stop.is_set, lambda report, event: event.set()),
                c.Component("b", "b", 0, lambda: False, next_step)
            ], stop, Mock())
        next_step.assert_not_called()

    def test_incomplete_install_fails(self):
        with self.assertRaisesRegex(RuntimeError, "verified"):
            c.install_selected([c.Component("k", "k", 0, lambda: False, Mock())], Event(), Mock())

    def test_cpu_defaults_and_installed_models(self):
        with patch.object(c, "nvidia_gpu", return_value=None), patch.object(c, "is_downloaded", return_value=True), \
                patch.object(c, "download_model") as download:
            plan = [x for x in c.options() if x.recommended]
            self.assertEqual([x.key for x in plan], [c.BASE, c.LARGE])
            c.install_selected(plan, Event(), Mock())
            download.assert_not_called()

    def test_gpu_and_summary_are_optional(self):
        gpu = Mock()
        gpu.name = "GPU"
        with patch.object(c, "nvidia_gpu", return_value=gpu), patch.object(c, "too_old_for_gpu_support", return_value=False), \
                patch.object(c, "wants_legacy_engine", return_value=False), patch.object(c.cuda_libs, "removal_scheduled", return_value=False):
            self.assertIn("cuda", [x.key for x in c.options() if x.recommended])
            self.assertNotIn("cuda", [x.key for x in c.options(False)])
            self.assertFalse(c.discussion().recommended)

    def test_low_space_checks_combined_cost(self):
        from pathlib import Path
        items = [c.Component(k, k, 500_000_000, Mock(), Mock()) for k in (c.BASE, c.LARGE)]
        with patch.object(c, "models_dir", return_value=Path.cwd()), patch.object(c.shutil, "disk_usage") as disk:
            disk.return_value.free = 1_000_000_000
            self.assertFalse(c.space_warning(items[:1]))
            self.assertIn("Low space", c.space_warning(items))

    def test_memory_aware_precision(self):
        from app.asr.hardware import GpuInfo, model_compute_type
        types = {"float16", "int8_float16"}
        busy = GpuInfo("busy", 8192, 3200)
        free = GpuInfo("free", 8192, 7000)
        self.assertEqual(model_compute_type(types, busy, "large"), "int8_float16")
        self.assertEqual(model_compute_type(types, busy, "base"), "float16")
        self.assertEqual(model_compute_type(types, free, "large"), "float16")
        self.assertEqual(model_compute_type({"float16"}, busy, "large"), "float16")
        self.assertEqual(model_compute_type({"int8_float32"}, busy, "large"), "int8")

    def test_device_selection(self):
        from app.asr import hardware
        with patch.object(hardware, "cuda_available", return_value=True) as probe:
            self.assertEqual(hardware.resolve_device("cpu"), "cpu")
            probe.assert_not_called()
            self.assertEqual(hardware.resolve_device("auto"), "cuda")
        with patch.object(hardware, "cuda_available", return_value=False):
            self.assertEqual(hardware.resolve_device("auto"), "cpu")
            self.assertEqual(hardware.resolve_device("cuda"), "cpu")
