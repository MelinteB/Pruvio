import unittest
from scripts.receipt_benchmark import score


class Benchmark(unittest.TestCase):
    def test_population(self):
        labels = [dict(id=str(i), total_bani=100+i, items_bani=[90, 20, -10, i],
                       expected_credits=1, tags=[("decimal","discount","weight","tip")[i%4]]) for i in range(100)]
        scans = [dict(**label, accepted=True, corrections=0, provider_calls=1, credits=1,
                      cost_micros_ron=1200, elapsed_ms=i+1) for i,label in enumerate(labels)]
        result = score(labels, scans)
        self.assertTrue(result["sample_complete"])
        self.assertEqual((result["exact_totals"],result["exact_line_amounts"],result["p95_ms"]), (100,100,95))
        scans[0].update(items_bani=[100], corrections=1)
        scans[1].update(total_bani=102)
        scans[2].update(accepted=False, credits=0)
        result = score(labels, scans[:-1])
        self.assertFalse(result["sample_complete"])
        self.assertEqual((result["failed"], result["credit_mismatches"],result["exact_totals"], result["exact_line_amounts"]), (2,1,97,97))
        self.assertEqual(result["cost_micros_ron"], 99*1200)
        with self.assertRaises(ValueError):
            score(labels, scans+scans)
        with self.assertRaises(ValueError):
            score(labels, [dict(scans[0], credits=True)])
        self.assertIsNone(score(labels, [])["p95_ms"])
