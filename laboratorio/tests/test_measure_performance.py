import subprocess
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

try:
    from laboratorio import measure_performance as measure
except ModuleNotFoundError:
    import measure_performance as measure


class MeasurePerformanceTests(unittest.TestCase):
    def test_failure_does_not_discard_partial_samples(self):
        first = {'ticks':1,'rss_bytes':4096,'pids':[1]}
        with patch.object(measure,'process_tree_usage',side_effect=[first,ProcessLookupError('missing statm')]):
            result=measure.measure_command('labwc','idle',['sleep','10'],interval=.01)
        self.assertEqual(result['status'],'failed')
        self.assertEqual(result['reason'],'missing statm')
        self.assertEqual(result['usage'][0]['rss_bytes'],4096)
        self.assertIsNone(result['usage'][1]['rss_bytes'])

    def test_timed_command_missing_binary(self):
        self.assertEqual(measure.run_command_timed(['/absent/probe'])['status'],'unavailable')

    def test_early_exit_is_not_a_complete_measurement(self):
        result=measure.measure_command('niri','idle',['true'],duration=10,interval=.01)
        self.assertEqual(result['status'],'failed')
        self.assertIn('early',result['reason'])

    def test_missing_process_is_not_reported_as_idle(self):
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(ProcessLookupError):
                measure.process_tree_usage(12, proc_root=Path(root))

    def test_measurement_deadline_is_a_normal_stop(self):
        report = measure.measure_command('labwc', 'idle', ['sleep','5'], duration=.06, interval=.02)
        self.assertEqual(report['status'], 'ok')
        self.assertIsNone(report['usage'][0]['cpu'])

    def test_missing_program_preserves_backend_report(self):
        report = measure.measure_command('niri', 'idle', ['/nonexistent/absent'])
        self.assertEqual(report['status'], 'unavailable')
        self.assertIn('reason', report)

    def test_process_tree_reads_cpu_and_rss_from_proc(self):
        with tempfile.TemporaryDirectory() as root:
            proc = Path(root)
            (proc / '12').mkdir()
            (proc / '12' / 'stat').write_text(
                '12 (qs) S 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30 31 32 33 34 35 36 37 38 39\n')
            (proc / '12' / 'statm').write_text('10 4 0 0 0 0 0')
            result = measure.process_tree_usage(12, proc_root=proc, page_size=4096)
        self.assertEqual(result, {'ticks': 23, 'rss_bytes': 16384, 'pids': [12]})

    def test_timed_command_returns_timeout_without_leaking_process(self):
        result = measure.run_command_timed(['python3', '-c', 'import time; time.sleep(2)'], timeout=.01)
        self.assertEqual(result['status'], 'timeout')
        self.assertIsNotNone(result['returncode'])

    def test_scenario_name_is_part_of_report(self):
        report = measure.measure_command('niri', 'idle', ['true'], duration=.01, interval=.005)
        self.assertEqual(report['backend'], 'niri')
        self.assertEqual(report['scenario'], 'idle')
        self.assertGreaterEqual(report['samples'], 1)
        self.assertIn('cpu', report['usage'][0])

    def test_all_backend_mode_keeps_one_report_per_backend(self):
        reports = measure.measure_backends(('hyprland', 'niri'), 'idle', ['true'], duration=.01)
        self.assertEqual([report['backend'] for report in reports], ['hyprland', 'niri'])


if __name__ == '__main__':
    unittest.main()
