"""Regression tests for failure classification and retained solver incumbents."""
import tempfile
import unittest
from pathlib import Path

from benchmark_ndrs import classify_result


class ResultTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'result.txt'

    def result(self, complete=1, nodes=1):
        self.path.write_text(f'ObjectiveValue: 2\nTimeElapsed: 1\nCompletedBeforeMaxTime: {complete}\nNrNodes:{nodes}\n' + ('0 0\n' if nodes else ''))

    def test_completed(self):
        self.result()
        self.assertEqual(classify_result(0, '', self.path)['status'], 'ok')

    def test_empty_header_on_external_timeout(self):
        self.path.touch()
        self.assertEqual(classify_result(124, '', self.path, True)['status'], 'wall_timeout')

    def test_truncated_output(self):
        self.path.write_text('ObjectiveValue: 2\n')
        self.assertEqual(classify_result(0, '', self.path)['status'], 'invalid_output')

    def test_solver_empty_timeout(self):
        self.result(0, 0)
        self.assertEqual(classify_result(0, 'Time limit reached', self.path, True)['status'], 'solver_time_limit_no_nonempty_solution')

    def test_solver_retains_incumbent(self):
        self.result(0, 1)
        result = classify_result(0, 'Time limit reached', self.path, True)
        self.assertEqual(result['status'], 'solver_time_limit_with_solution')
        self.assertEqual(result['objective'], 2)

    def test_memory_failure(self):
        self.assertEqual(classify_result(134, 'std::bad_alloc', self.path)['status'], 'memory_allocation_failure')

    def test_license_service_failure(self):
        self.path.touch()
        self.assertEqual(classify_result(134, 'SSL: token.gurobi.com', self.path, True)['status'], 'license_service_error')

    def test_no_solution(self):
        self.assertEqual(classify_result(0, 'No solution found', self.path)['status'], 'no_solution')


if __name__ == '__main__':
    unittest.main()
