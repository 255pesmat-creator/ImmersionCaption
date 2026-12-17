"""Offline engine tests use deterministic fake model artifacts and clocks."""
import hashlib
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

from app.summary import component as c
from app.summary.context import snapshot, under_pressure, result_kind, unanswered
from app.ui.caption_model import CaptionModel


class SummaryContextTests(unittest.TestCase):
    def setUp(self):
        self.model = CaptionModel()
        self.model.add_final('First', 0, 1)
        self.model.add_final('Second', 1, 2)
        self.model.set_partial('Unfinished', '')
        self.line = NS(valid=True, caption_position=1.5, output_latency=.1, oldest=0, period=.02)

    def test_no_early_captions(self):
        self.assertEqual(snapshot(self.model, self.line).text, 'First')
        self.line.caption_position = 2.05
        self.assertEqual(snapshot(self.model, self.line).text, 'First')
        self.line.caption_position = 2.2
        self.assertEqual(snapshot(self.model, self.line).text, 'First\nSecond')

    def test_seek_discards_inflight(self):
        req = snapshot(self.model, self.line)
        self.line.valid = False
        self.assertFalse(req.current(snapshot(self.model, self.line)))
        self.assertFalse(req.current(snapshot(self.model, None)))

    def test_rewind(self):
        req = snapshot(self.model, self.line)
        self.line.caption_position = .5
        self.assertFalse(req.current(snapshot(self.model, self.line)))

    def test_queued_rewind(self):
        self.line.commands = ['back']
        self.assertEqual(snapshot(self.model, self.line).text, '')

    def test_retention(self):
        self.line.oldest = 20
        self.assertFalse(snapshot(self.model, self.line).captions)
        self.assertEqual(snapshot(self.model, None, first=2).text, 'Second')

    def test_review(self):
        self.model.review(1)
        self.assertEqual(snapshot(self.model, None).text, 'First')

    def test_history_limit(self):
        for i in range(2, 40):
            self.model.add_final(str(i), i, i+1)
        self.assertEqual(len(snapshot(self.model, None).captions), 10)
        self.model.clear()
        self.assertFalse(snapshot(self.model, None).captions)

    def test_paused_first_sentence_uses_only_heard_words(self):
        from app.summary.context import still_heard
        model = CaptionModel()
        model.add_final("We won the match", 0, 4)
        self.line.paused = True
        req = snapshot(model,self.line,timings={1: ((0,.4,0,2),(.5,1,3,6),(1.2,2,7,10))})
        self.assertEqual(req.text, "We won")
        from app.summary.context import brief
        self.assertNotIn("spoiler", brief(req,{1:"spoiler"}))
        self.assertTrue(still_heard(req, model, self.line))
        self.line.caption_position=.7
        self.assertFalse(still_heard(req,model,self.line))

    def test_previous_context_survives_silence(self):
        self.line.caption_position=190.
        self.model.add_final("Spoiler", 190, 194)
        self.assertEqual(snapshot(self.model, self.line).text, "First\nSecond")
        self.line.offset=180.
        self.assertFalse(snapshot(self.model,self.line).captions)

    def test_pressure(self):
        self.assertTrue(under_pressure(NS(starved=True, waiting=False)))
        self.assertTrue(under_pressure(NS(complete=False, ready=2., caption_position=1.6, buffering=False)))
        self.assertFalse(under_pressure(NS(complete=True, ready=2.)))

    def test_safeguards(self):
        self.assertTrue(unanswered('「本当ですか？」'))
        self.assertEqual(result_kind('What happened?', 'They passed.', 'stop'), 'excerpt')
        self.assertEqual(result_kind('雨です。', 'Rain expected at 7.', 'stop'), 'excerpt')
        self.assertEqual(result_kind('雨です。', 'It is raining.', 'length'), 'excerpt')
        self.assertEqual(result_kind('雨です。', 'It is raining.', 'stop'), 'summary')


class ComponentTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        def mock(name, value):
            p = patch.object(c, name, value)
            p.start()
            self.addCleanup(p.stop)
        mock('local_data_dir', lambda: self.root)
        with zipfile.ZipFile(self.root/'cpu.zip','w') as archive:
            for name in [c.SERVER, 'llama.dll', 'ggml.dll', 'llama-server-impl.dll',
                         '../other.dll', 'junk.exe', 'ggml-cpu-../../other.dll']:
                archive.writestr(name, b'test')
        (self.root/'model').write_bytes(b'weights')
        for field, name in [('RUNTIME','cpu.zip'), ('MODEL','model')]:
            data = (self.root/name).read_bytes()
            mock(field, c.Artifact(name, '', len(data), hashlib.sha256(data).hexdigest()))

    def test_install_remove(self):
        progress = []
        c.install(progress.append, lambda:False, self.root)
        self.assertTrue(c.installed())
        self.assertEqual(progress[-1],100)
        self.assertFalse((c.folder()/'junk.exe').exists())
        self.assertFalse((c.folder().parent/'other.dll').exists())
        c.remove()
        self.assertFalse(c.installed())
        self.assertTrue((self.root/'model').exists())

    def test_cancel(self):
        with self.assertRaises(c.Cancelled):
            c.install(lambda _:None, lambda:True, self.root)
        self.assertFalse(c.installed())

    def test_bad_hash(self):
        (self.root/'model').write_bytes(b'corrupt')
        with self.assertRaises(ValueError):
            c.install(lambda _:None, lambda:False, self.root)
        self.assertFalse(c.folder().exists())


class ServiceTests(unittest.TestCase):
    def test_priority_interrupt_is_normal_completion(self):
        from threading import Event
        from app.ui.summary_service import SummaryService
        from unittest.mock import Mock
        service = Mock(pending=None)
        service.start.side_effect = lambda req, text: SummaryService.start(service, req, text)
        service.busy.return_value = False
        service.job = None
        service.loaded = False
        service.last = None

        def interrupt(text, pack, cancel):
            self.assertIsInstance(cancel, Event)
            cancel.set()
            raise ConnectionResetError()

        service.engine.generate.side_effect = interrupt
        with patch('app.ui.summary_service.cfg') as cfg, patch.object(c, 'installed', return_value=True), \
                patch('app.ui.summary_service.run_async', side_effect=lambda task, done, *_: done(task())):
            cfg.get.return_value = True
            self.assertTrue(SummaryService.request(service, sample=True))
        self.assertIsNone(service.job)
        service.failed.emit.assert_not_called()
        service.ready.emit.assert_not_called()

    def test_disabled_engine_is_lazy(self):
        from app.ui.summary_service import SummaryService
        from unittest.mock import Mock
        service = Mock(job=None, engine=None)
        with patch('app.ui.summary_service.cfg') as cfg:
            cfg.get.return_value = False
            self.assertFalse(SummaryService.request(service, sample=True))
        self.assertIsNone(service.engine)

    def test_question_needs_a_report_not_an_answer(self):
        self.assertEqual(result_kind("面接はどうでしたか？", "Someone asks how the interview went.", "stop"), "summary")
        self.assertEqual(result_kind("面接はどうでしたか？", "They got the job.", "stop"), "excerpt")
        self.assertEqual(result_kind("A short remark.", "A short remark.", "stop"), "excerpt")


class PriorityTests(unittest.TestCase):
    def test_file_pressure(self):
        from app.summary.context import should_defer
        file = NS(buffering=False, complete=False, caption_position=10., ready=10.5)
        self.assertFalse(should_defer('Balanced', file, True))
        self.assertTrue(should_defer('Conservative', file, False))
        file.buffering = True
        self.assertTrue(should_defer('Balanced', file, False))
        self.assertFalse(should_defer('Responsive', file, True))
        file.paused = True
        for mode in ("Balanced", "Conservative", "Responsive"):
            self.assertFalse(should_defer(mode, file, True))
        file.paused = False
        file.complete = True
        self.assertFalse(should_defer('Balanced', file, False))

    def test_live_pressure(self):
        from app.summary.context import should_defer
        line = NS(paused=False, waiting=True, starved=False)
        self.assertTrue(should_defer('Balanced', line, False))
        self.assertFalse(should_defer('Responsive', line, True))
        line.paused = True
        self.assertFalse(should_defer('Balanced', line, True))
        self.assertFalse(should_defer('Balanced', None, True))
        self.assertTrue(should_defer('Conservative', None, True))

    def test_pin_and_rewind(self):
        from app.summary.context import still_heard
        model = CaptionModel()
        model.add_final('Pin this line',0.,1.)
        line = NS(period=.02,oldest=0,valid=True,caption_position=1.5)
        frozen = snapshot(model,line)
        for i in range(1,15):
            model.add_final(str(i),i,i+1)
        line.caption_position=20.
        self.assertTrue(still_heard(frozen,model,line))
        self.assertFalse(still_heard(frozen,model,None))
        line.caption_position=.9
        self.assertFalse(still_heard(frozen,model,line))
        line.caption_position=20.
        model.review(0)
        self.assertFalse(still_heard(frozen,model,line))
        model.review(None)
        model.finals[0]='Changed'
        self.assertFalse(still_heard(frozen,model,line))

