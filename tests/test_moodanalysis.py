import hashlib
import os
import tempfile
import threading
import time
import unittest
from unittest import mock

import numpy as np

from psytags import genremood, moodanalysis as ma
from psytags.i18n import tr


def _values(**kw):
    """Activations at their reference level (lift 1) except the named classes."""
    return [kw.get(n, ma.REFERENCE[n]) for n in ma.MOOD_CLASSES]


class PickMoodsTests(unittest.TestCase):
    def test_nothing_above_the_thresholds(self):
        self.assertEqual(ma.pick_moods(_values()), [])

    def test_needs_value_and_lift(self):
        # "party" reaches lift 2 but stays below the minimum value
        self.assertEqual(ma.pick_moods(_values(party=0.03)), [])
        # "energetic" has a high value but lift below 1.2
        self.assertGreater(ma.REFERENCE["energetic"] * 1.1, ma.LEVELS["normal"].min_value)
        self.assertEqual(ma.pick_moods(_values(energetic=ma.REFERENCE["energetic"] * 1.1)), [])

    def test_ranked_by_value_times_lift(self):
        got = ma.pick_moods(_values(energetic=0.33, heavy=0.15, powerful=0.07))
        self.assertEqual(got, ["Energetic", "Heavy", "Powerful"])

    def test_at_most_four_and_no_duplicates(self):
        got = ma.pick_moods(_values(uplifting=0.2, inspiring=0.2, motivational=0.2, happy=0.3,
                                    sad=0.3, dark=0.4, epic=0.4))
        self.assertEqual(len(got), 4)
        self.assertEqual(len(set(got)), 4)

    def test_themes_never_become_moods(self):
        self.assertEqual(ma.pick_moods(_values(film=0.9, trailer=0.9, corporate=0.9, advertising=0.9)), [])

    def test_descriptive_classes_have_names(self):
        for name, label in (("action", "Action"), ("adventure", "Adventure"), ("ballad", "Ballad"), ("cool", "Cool"),
                            ("deep", "Deep"), ("fast", "Fast"), ("funny", "Funny"), ("love", "Romantic"),
                            ("melodic", "Melodic"), ("retro", "Retro"), ("slow", "Slow")):
            self.assertEqual(ma.pick_moods(_values(**{name: 0.5})), [label])

    def test_love_and_romantic_count_once(self):
        self.assertEqual(ma.pick_moods(_values(love=0.5, romantic=0.2)), ["Romantic"])

    def test_thirty_three_names(self):
        self.assertEqual(len(set(ma.MOOD_NAMES.values())), 33)

    def test_names_are_in_the_vocabulary(self):
        known = set(genremood.MOODS)        # "Ballad" is also a genre, see the next test
        self.assertEqual(set(ma.MOOD_NAMES.values()) - known, {"Ballad"})

    def test_ballad_from_lastfm_stays_a_genre(self):
        self.assertEqual(genremood.classify([("ballad", 100)]), (["Ballad"], []))


class FeatureTests(unittest.TestCase):
    def test_filterbank(self):
        fb = ma.filterbank()
        self.assertEqual(fb.shape, (96, 257))
        self.assertGreaterEqual(float(fb.min()), 0.0)
        self.assertAlmostEqual(float(fb[95].sum()) * 31.25, 1.0, delta=0.05)  # unit_tri: area 1

    def test_too_short(self):
        self.assertIsNone(ma.melspec(np.zeros(1000, dtype=np.float32)))
        self.assertIsNone(ma.melspec(np.zeros(0, dtype=np.float32)))

    def test_melspec_shape_and_peak(self):
        t = np.arange(48000) / 16000.0
        y = np.sin(2 * np.pi * 1000 * t).astype(np.float32)
        mel = ma.melspec(y)
        self.assertEqual(mel.shape, (1 + (48000 + 256 - 512) // 256, 96))
        peak = int(mel[50:100].mean(axis=0).argmax())
        fb = ma.filterbank()
        centre = int(fb[peak].argmax()) * 31.25
        self.assertLess(abs(centre - 1000), 120)

    def test_the_frames_are_those_of_a_plain_loop(self):
        n = 4096 + 300                                  # more than one chunk
        y = np.random.default_rng(1).normal(0, 0.1, (n - 1) * ma.HOP + 100 + ma.FRAME // 2).astype(np.float32)
        mel = ma.melspec(y)
        self.assertEqual(mel.shape, (n, ma.BANDS))
        padded = np.concatenate([np.zeros(ma.FRAME // 2, dtype=np.float32), y])
        for i in (0, 1, 4095, 4096, n - 1):
            power = np.abs(np.fft.rfft(padded[i * ma.HOP:i * ma.HOP + ma.FRAME] * ma._WINDOW)) ** 2
            np.testing.assert_allclose(mel[i], np.log10(1 + 10000 * (ma._FB @ power)), rtol=1e-4, atol=1e-5)

    def test_patches(self):
        p = ma.patches(np.zeros((300, 96), dtype=np.float32))
        self.assertEqual(p.shape, (3, 128, 96))        # starts at 0, 62, 124


class ModelFileTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = d.name

    def _models(self, *contents):
        return {f"m{i}.onnx": (f"https://x/{i}", hashlib.sha256(c).hexdigest())
                for i, c in enumerate(contents)}

    def test_downloads_missing_files(self):
        calls = []

        def fetch(url):
            calls.append(url)
            return b"good"
        with mock.patch.object(ma, "MODELS", self._models(b"good")):
            ma.ensure_models(os.path.join(self.dir, "new"), fetch=fetch)
            ma.ensure_models(os.path.join(self.dir, "new"), fetch=fetch)
        self.assertEqual(calls, ["https://x/0"])       # second call finds a valid file

    def test_wrong_checksum_leaves_nothing_behind(self):
        with mock.patch.object(ma, "MODELS", self._models(b"good")):
            with self.assertRaises(ma.MoodError):
                ma.ensure_models(self.dir, fetch=lambda url: b"broken")
        self.assertEqual(os.listdir(self.dir), [])

    def test_broken_file_is_replaced(self):
        with open(os.path.join(self.dir, "m0.onnx"), "wb") as fh:
            fh.write(b"old")
        with mock.patch.object(ma, "MODELS", self._models(b"good")):
            ma.ensure_models(self.dir, fetch=lambda url: b"good")
        with open(os.path.join(self.dir, "m0.onnx"), "rb") as fh:
            self.assertEqual(fh.read(), b"good")

    def test_decode_without_ffmpeg(self):
        with mock.patch.object(ma.shutil, "which", return_value=None):
            with self.assertRaises(ma.MoodError):
                ma.decode("x.mp3")


class AnalyzeFilesTests(unittest.TestCase):
    def test_bad_files_do_not_stop_the_run(self):
        def moods_of(path):
            if path == "bad":
                raise RuntimeError("corrupt")
            return None if path == "short" else ["Dark"] if path == "a" else []
        done = []
        r = ma.analyze_files(["a", "bad", "short", "b"], moods_of,
                             on_progress=lambda n, total: done.append((n, total)), workers=2)
        self.assertEqual(r.found, {"a": ["Dark"]})
        self.assertEqual(sorted(r.empty), ["b", "short"])
        self.assertEqual(r.failed, ["bad"])
        self.assertEqual(max(done), (4, 4))

    def test_stop_keeps_finished_songs(self):
        seen = []

        def moods_of(path):
            seen.append(path)
            return ["Calm"]
        r = ma.analyze_files(["a", "b", "c", "d"], moods_of, should_stop=lambda: len(seen) >= 2, workers=1)
        self.assertEqual(sorted(r.found), ["a", "b"])


class ThreadTests(unittest.TestCase):
    """Each song in progress holds about 600 MB: small computers analyze fewer at once."""

    def test_a_dual_core_analyzes_two_songs(self):
        self.assertEqual(ma.song_threads(2), 2)
        self.assertEqual(ma.song_threads(4), 2)            # two cores with hyper-threading

    def test_a_large_processor_stays_at_four(self):
        self.assertEqual(ma.song_threads(12), 4)
        self.assertEqual(ma.song_threads(32), 4)

    def test_one_core_one_song(self):
        self.assertEqual(ma.song_threads(1), 1)

    def test_the_model_threads_fill_the_processor(self):
        self.assertEqual(ma.model_threads(12), 3)          # as before: 4 songs x 3
        self.assertEqual(ma.model_threads(4), 2)
        self.assertEqual(ma.model_threads(2), 1)


if __name__ == "__main__":
    unittest.main()


class _Session:
    """Stands in for an onnxruntime session; counts how many runs overlap."""

    def __init__(self, providers, fail=False, delay=0.0):
        self.providers, self.fail, self.delay = providers, fail, delay
        self.busy = self.most = 0
        self.lock = threading.Lock()

    def get_providers(self):
        return self.providers

    def run(self, _names, feeds):
        with self.lock:
            self.busy += 1
            self.most = max(self.most, self.busy)
        try:
            if self.fail:
                raise RuntimeError("device removed")
            if self.delay:
                time.sleep(self.delay)
            x = next(iter(feeds.values()))
            return [np.zeros((len(x), 4), dtype=np.float32)]
        finally:
            with self.lock:
                self.busy -= 1


DML = ["DmlExecutionProvider", "CPUExecutionProvider"]
WEBGPU = ["WebGpuExecutionProvider", "CPUExecutionProvider"]
CPU = ["CPUExecutionProvider"]


class BackendTests(unittest.TestCase):
    """Windows uses DirectML, Linux and macOS the WebGPU plugin."""

    def test_windows_with_directml(self):
        with mock.patch.object(ma, "_available_providers", lambda: DML):
            self.assertEqual(ma.gpu_backend("win32"), "dml")

    def test_windows_without_directml(self):
        with mock.patch.object(ma, "_available_providers", lambda: CPU):
            self.assertIsNone(ma.gpu_backend("win32"))

    def test_linux_and_macos_with_a_webgpu_device(self):
        with mock.patch.object(ma, "_webgpu_devices", lambda: ["card"]):
            self.assertEqual(ma.gpu_backend("linux"), "webgpu")
            self.assertEqual(ma.gpu_backend("darwin"), "webgpu")

    def test_without_the_plugin_there_is_no_device(self):
        with mock.patch.dict("sys.modules", {"onnxruntime_ep_webgpu": None}):
            self.assertEqual(ma._webgpu_devices(), [])
            self.assertIsNone(ma.gpu_backend("linux"))


class DeviceTests(unittest.TestCase):
    """The models run on the graphics card when wanted and possible, else on the processor."""

    def setUp(self):
        self.opened = []
        self.gpu = _Session(DML)
        self.cpu = _Session(CPU)
        self.gpu_fails_to_start = False
        self.backend = "dml"
        for name, value in (("_ffmpeg", lambda: "ffmpeg"), ("_sessions", self._sessions),
                            ("gpu_backend", lambda: self.backend),
                            ("decode", lambda _p: np.zeros(16000, dtype=np.float32)),
                            ("melspec", lambda _y: np.zeros((200, ma.BANDS), dtype=np.float32)),
                            ("patches", lambda _m: np.zeros((3, ma.PATCH, ma.BANDS), dtype=np.float32))):
            patcher = mock.patch.object(ma, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def _sessions(self, _folder, backend):
        self.opened.append(backend)
        if backend and self.gpu_fails_to_start:
            raise RuntimeError("no device")
        return (self.gpu, self.gpu) if backend else (self.cpu, self.cpu)

    def test_the_graphics_card_is_used_when_wanted(self):
        a = ma.Analyzer("models", use_gpu=True)
        self.assertTrue(a.on_gpu)
        self.assertEqual(len(a.song_values("a.mp3")), 4)
        self.assertEqual(self.opened, [None, "dml"])

    def test_without_a_graphics_backend_the_cpu_is_used(self):
        self.backend = None
        a = ma.Analyzer("models", use_gpu=True)
        self.assertFalse(a.on_gpu)
        self.assertEqual(self.opened, [None])

    def test_switched_off_never_asks_for_the_gpu(self):
        a = ma.Analyzer("models")
        self.assertFalse(a.on_gpu)
        self.assertEqual(self.opened, [None])

    def test_a_gpu_that_fails_to_start_falls_back(self):
        self.gpu_fails_to_start = True
        a = ma.Analyzer("models", use_gpu=True)
        self.assertFalse(a.on_gpu)
        self.assertEqual(len(a.song_values("a.mp3")), 4)

    def test_a_session_that_quietly_stays_on_the_cpu_counts_as_cpu(self):
        self.gpu = _Session(CPU)
        a = ma.Analyzer("models", use_gpu=True)
        self.assertFalse(a.on_gpu)

    def test_failing_gpu_run_switches_to_cpu_and_retries(self):
        self.gpu.fail = True
        a = ma.Analyzer("models", use_gpu=True)
        self.assertEqual(len(a.song_values("a.mp3")), 4)
        self.assertFalse(a.on_gpu)
        self.assertEqual(len(a.song_values("b.mp3")), 4)
        self.assertEqual(self.opened, [None, "dml"])

    def test_a_failing_cpu_run_still_raises(self):
        self.cpu.fail = True
        a = ma.Analyzer("models")
        with self.assertRaises(RuntimeError):
            a.song_values("a.mp3")

    def test_gpu_runs_never_overlap(self):
        self.gpu.delay = 0.01
        a = ma.Analyzer("models", use_gpu=True)
        r = ma.analyze_files([f"{n}.mp3" for n in range(8)], lambda p: a.song_values(p).tolist(), workers=4)
        self.assertEqual(len(r.failed), 0)
        self.assertEqual(self.gpu.most, 1)

    def test_directml_is_taken_without_a_comparison(self):
        self.gpu.delay = 0.02
        a = ma.Analyzer("models", use_gpu=True)
        self.assertTrue(a.on_gpu)

    def test_webgpu_slower_than_the_processor_is_not_used(self):
        # a software Vulkan driver without a real graphics card
        self.backend, self.gpu = "webgpu", _Session(WEBGPU, delay=0.02)
        a = ma.Analyzer("models", use_gpu=True)
        self.assertFalse(a.on_gpu)

    def test_webgpu_faster_than_the_processor_is_used(self):
        self.backend, self.gpu, self.cpu = "webgpu", _Session(WEBGPU), _Session(CPU, delay=0.02)
        a = ma.Analyzer("models", use_gpu=True)
        self.assertTrue(a.on_gpu)

    def test_the_device_is_named_and_logged(self):
        with self.assertLogs("psytags.moodanalysis", "INFO") as log:
            a = ma.Analyzer("models", use_gpu=True)
        self.assertEqual(a.device_text(), tr("Rechnet auf der Grafikkarte"))
        self.assertIn("graphics card (dml)", log.output[-1])

    def test_switched_off_names_the_processor(self):
        with self.assertLogs("psytags.moodanalysis", "INFO") as log:
            a = ma.Analyzer("models")
        self.assertEqual(a.device_text(), tr("Rechnet auf dem Prozessor"))
        self.assertIn("switched off", log.output[-1])

    def test_a_card_that_fails_to_start_is_named_with_its_reason_in_the_log(self):
        self.gpu_fails_to_start = True
        with self.assertLogs("psytags.moodanalysis", "WARNING") as log:
            a = ma.Analyzer("models", use_gpu=True)
        self.assertEqual(a.device_text(), tr("Grafikkarte nicht nutzbar, der Prozessor rechnet"))
        self.assertIn("no device", log.output[0])

    def test_a_card_that_fails_during_the_run_is_named_too(self):
        self.gpu.fail = True
        a = ma.Analyzer("models", use_gpu=True)
        with self.assertLogs("psytags.moodanalysis", "WARNING") as log:
            a.song_values("a.mp3")
        self.assertEqual(a.device_text(), tr("Grafikkarte nicht nutzbar, der Prozessor rechnet"))
        self.assertIn("device removed", log.output[0])

    def test_a_slower_card_is_no_failure(self):
        self.backend, self.gpu = "webgpu", _Session(WEBGPU, delay=0.02)
        with self.assertLogs("psytags.moodanalysis", "INFO") as log:
            a = ma.Analyzer("models", use_gpu=True)
        self.assertEqual(a.device_text(), tr("Rechnet auf dem Prozessor"))
        self.assertIn("faster", log.output[-1])


class ProgressTests(unittest.TestCase):
    """The progress window says what does the work, also after a change during the run."""

    def test_the_hint_follows_the_device(self):
        from psytags.ui import mainwindow
        shown, texts = [], ["card", "card", "processor"]
        changed = threading.Event()

        def set_hint(text):
            shown.append(text)
            if text == "processor":
                changed.set()
        dlg = mock.MagicMock()
        dlg.stop.is_set.return_value = False
        dlg.set_hint.side_effect = set_hint
        analyzer = mock.MagicMock()
        # the song lasts until the window has followed, however slow the machine is
        analyzer.moods.side_effect = lambda *_a: changed.wait(30) and None
        analyzer.device_text.side_effect = lambda: texts.pop(0) if len(texts) > 1 else texts[0]
        win = mock.MagicMock()
        win._background.side_effect = lambda _text, job: job()
        win.opts.mood_level = "normal"
        with mock.patch.object(ma, "ensure_models"), mock.patch.object(ma, "Analyzer", return_value=analyzer), \
                mock.patch.object(mainwindow, "_StayingProgress", return_value=dlg):
            mainwindow.MainWindow.analyze_moods(win, [mock.MagicMock(path="a.mp3")])
        self.assertEqual(shown, ["card", "processor"])
