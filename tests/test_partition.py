import unittest
from taxi.partition import Partition

class PartitionTests(unittest.TestCase):
    def test_boundaries_and_splits(self):
        self.assertEqual(Partition.parse('2024-12').end.isoformat(), '2025-01-01T00:00:00')
        self.assertEqual(Partition.parse('2024-01').split, 'train')
        self.assertEqual(Partition.parse('2025-01').split, 'validation')
        self.assertEqual(Partition.parse('2025-03').split, 'validation')
        self.assertEqual(Partition.parse('2025-04').split, 'test')
        self.assertEqual(Partition.parse('2025-06').split, 'test')
        self.assertEqual(Partition.parse('2025-07').split, 'update')

    def test_cursor_and_validation(self):
        p = Partition.parse('2024-01')
        self.assertIn("trip_id > 'abc123'", p.params(2, ('2024-01-01T00:00:00.000', 'abc123'))['$where'])
        for value in ('2023-12', '2024-13', '24-01', '2024-1'):
            with self.assertRaises(ValueError):
                Partition.parse(value)
        with self.assertRaises(ValueError):
            p.params(2, ('2024-02-01T00:00:00.000', 'abc123'))
        with self.assertRaises(ValueError):
            p.params(0)

if __name__ == '__main__':
    unittest.main()
