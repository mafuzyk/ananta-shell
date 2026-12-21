import json
import tempfile
import unittest
from pathlib import Path

try:
    from laboratorio import performance_metrics as metrics
except ModuleNotFoundError:
    import performance_metrics as metrics


class PerformanceMetricsTests(unittest.TestCase):
    def test_cpu_percent_uses_process_and_wall_clock_deltas(self):
        self.assertEqual(metrics.cpu_percent(10, 14, 4, 2), 50.0)
        self.assertEqual(metrics.cpu_percent(10, 10, 4, 2), 0.0)
        self.assertEqual(metrics.cpu_percent(10, 20, 0, 2), -1.0)

    def test_summarize_reports_median_and_p95_for_each_metric(self):
        samples = [
            metrics.Sample(cpu=10, memory=20, launcher_ms=100, settings_ms=200),
            metrics.Sample(cpu=20, memory=30, launcher_ms=120, settings_ms=220),
            metrics.Sample(cpu=30, memory=40, launcher_ms=140, settings_ms=240),
            metrics.Sample(cpu=40, memory=50, launcher_ms=160, settings_ms=260),
        ]

        report = metrics.summarize('niri', 'idle', samples)

        self.assertEqual(report['backend'], 'niri')
        self.assertEqual(report['scenario'], 'idle')
        self.assertEqual(report['samples'], 4)
        self.assertEqual(report['metrics']['cpu']['median'], 25)
        self.assertEqual(report['metrics']['cpu']['p95'], 40)
        self.assertEqual(report['metrics']['launcher_ms']['mean'], 130)

    def test_summarize_rejects_invalid_numeric_samples(self):
        with self.assertRaises(ValueError):
            metrics.Sample(cpu=float('nan'), memory=20, launcher_ms=1, settings_ms=1)
        with self.assertRaises(ValueError):
            metrics.Sample(cpu=101, memory=20, launcher_ms=1, settings_ms=1)

    def test_compare_keeps_missing_backends_explicit(self):
        reports = [metrics.summarize('hyprland', 'idle', [
            metrics.Sample(cpu=10, memory=20, launcher_ms=1, settings_ms=2),
        ])]

        result = metrics.compare(reports, backends=('hyprland', 'niri'))

        self.assertEqual(result['backends']['hyprland']['status'], 'ok')
        self.assertEqual(result['backends']['niri']['status'], 'unavailable')

    def test_write_report_is_stable_json(self):
        report = metrics.summarize('labwc', 'settings', [
            metrics.Sample(cpu=1, memory=2, launcher_ms=3, settings_ms=4),
        ])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'report.json'
            metrics.write_report(path, report)
            loaded = json.loads(path.read_text())
        self.assertEqual(loaded, report)

    def test_report_preserves_other_files_and_last_valid_result(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'report.json'
            other = Path(folder) / 'unrelated'
            other.write_text('keep')
            path.with_name('.report.json.tmp').symlink_to(other)
            metrics.write_report(path, {'version': 1})
            self.assertEqual(other.read_text(), 'keep')
            with self.assertRaises(ValueError):
                metrics.write_report(path, {'cpu': float('nan')})
            self.assertEqual(json.loads(path.read_text()), {'version': 1})


if __name__ == '__main__':
    unittest.main()
