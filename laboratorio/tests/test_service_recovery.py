import unittest

try:
    from laboratorio.service_recovery import RecoveryState
except ModuleNotFoundError:
    from service_recovery import RecoveryState


class ServiceRecoveryTests(unittest.TestCase):
    def test_failure_uses_exponential_backoff_and_stops_after_three_attempts(self):
        state = RecoveryState(max_attempts=3, base_delay=1)

        self.assertEqual(state.failure(10), {'attempt': 1, 'delay': 1, 'next_retry_at': 11})
        self.assertEqual(state.failure(11), {'attempt': 2, 'delay': 2, 'next_retry_at': 13})
        self.assertEqual(state.failure(13), {'attempt': 3, 'delay': 4, 'next_retry_at': 17})
        self.assertIsNone(state.failure(17))

    def test_brief_ready_signal_does_not_reset_crash_loop(self):
        state = RecoveryState()
        for attempt, now in enumerate((0, 5, 12), 1):
            retry = state.failure(now)
            self.assertEqual(retry['attempt'],attempt)
            state.ready(retry['next_retry_at'])
            state.confirm_stable(retry['next_retry_at']+1)
            self.assertEqual(state.status(now+5)['state'],'recovering')
        self.assertIsNone(state.failure(20))

    def test_full_stability_period_renews_retry_budget(self):
        state = RecoveryState()
        state.failure(0)
        state.ready(10)
        state.confirm_stable(69)
        self.assertEqual(state.status(69)['restartCount'],1)
        state.confirm_stable(70)
        self.assertEqual(state.status(70)['state'],'healthy')

    def test_success_clears_failure_state(self):
        state = RecoveryState(max_attempts=3, base_delay=1)
        state.failure(10)
        state.success()
        self.assertEqual(state.status(20), {
            'state': 'healthy', 'restartCount': 0, 'lastFailure': None, 'nextRetryAt': None,
        })

    def test_status_exposes_waiting_and_exhausted_states(self):
        state = RecoveryState(max_attempts=1, base_delay=2)
        state.failure(10)
        self.assertEqual(state.status(11)['state'], 'waiting')
        self.assertEqual(state.status(12)['state'], 'exhausted')


if __name__ == '__main__':
    unittest.main()
