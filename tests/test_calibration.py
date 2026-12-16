import os,sys,unittest,tempfile,subprocess
from unittest.mock import Mock,patch
from pathlib import Path
from app.asr.calibration import recommend, alternatives, budget, calibrated_cost
from app.asr.hardware import GpuInfo


class SetupTests(unittest.TestCase):
    def test_capacity(self):
        gpu=GpuInfo("RTX",12288,9000,(8,9))
        self.assertEqual(recommend(gpu, True),"whisper-large-v3")
        self.assertEqual(recommend(gpu, False),"whisper-base")
        self.assertEqual(recommend(None, False),"whisper-base")
        self.assertEqual(recommend(GpuInfo("Test",4096,1900,(8,0)),True),"whisper-small")
        self.assertEqual(alternatives("whisper-base"),[])
        self.assertNotIn("whisper-large-v3-turbo",alternatives("whisper-large-v3"))

    def test_offline_audio(self):
        from app.asr.calibration import measure
        backend = Mock()
        backend.transcribe.return_value.text = "test"
        with patch("app.immersion.packs.ja.mix.analyze",return_value=[]):
            result = measure(backend)
        self.assertIsNotNone(result["english"])
        self.assertEqual(backend.transcribe.call_count,2)
        sample = backend.transcribe.call_args.args[0]
        self.assertEqual(len(sample),105600)
        self.assertGreater(sample.max(),.01)

    def test_budget(self):
        result=dict(asr=.8,english=1.,lookup=.1)
        self.assertEqual(budget(result,False),9)
        self.assertEqual(budget(result,True),10)
        self.assertGreater(budget(dict(result,asr=6.5),False),12)
        self.assertIsNone(budget(dict(result,english=None),True))

    def test_cache_and_retest(self):
        backend=Mock(compute_type="int8")
        with tempfile.TemporaryDirectory() as d, patch("app.paths.local_data_dir",return_value=Path(d)), \
                patch("app.asr.calibration.measure",return_value=dict(asr=.5,english=.4,lookup=.01)) as measure:
            for force in [False,False,True]:
                calibrated_cost(backend,"whisper-base","cpu",force)
            self.assertEqual(measure.call_count,2)

    def test_setup_ui(self):
        with tempfile.TemporaryDirectory() as folder:
            subprocess.run([sys.executable,"-c",SCENARIO],cwd=Path(__file__).resolve().parents[1],
                           env=dict(os.environ,ALC_DATA_DIR=folder,QT_QPA_PLATFORM="offscreen"),
                           check=True,timeout=40)

SCENARIO="""
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
app=QApplication([])
from app.ui.main_window import MainWindow
from app.ui.setup_dialog import FirstRunDialog
from app.asr.hardware import GpuInfo
from app.config import cfg
with patch('app.ui.main_window.run_async'), patch('app.ui.main_window.warm_up_native_libraries'):
    w=MainWindow()
try:
    QTest.qWait(250)
    gpu=GpuInfo("RTX",12288,9000,(8,9))
    d=FirstRunDialog("RTX",False,gpu,":none",w)
    assert d.choices().model_id=="whisper-large-v3" and d.choices().gpu_support
    assert d.yesButton.isEnabled()
    d.gpu_box.click()
    assert d.choices().model_id=="whisper-base"
    d.mode.setCurrentIndex(2)
    assert not d.choices().automatic and d.choices().model_id=="whisper-medium"
    d.mode.setCurrentIndex(0)
    assert len(w.live._model_ids)==4
    w.models_page.advanced.click()
    assert len(w.live._model_ids)>4
    with patch.object(w,'download_model') as download:
        w._apply_setup(d.choices())
        download.assert_called_once_with('whisper-base', study=True)
    s=w.immersion
    s.sync.click()
    s.set_calibration(11)
    assert s.delay.currentText()=='11.0 s',s.delay.currentText()
    s.sync.click()
    assert s.delay.currentData()==2000
    w._loading_study=True
    w._testing=w.controller.model_id='whisper-large-v3'
    w.controller.device='cpu'
    with patch.object(w,'download_model') as download:
        w._on_calibrated('whisper-large-v3','cpu',dict(asr=6.5,english=6.,lookup=.01))
        download.assert_called_once_with('whisper-base', study=True)
finally:
    w.close()
"""
