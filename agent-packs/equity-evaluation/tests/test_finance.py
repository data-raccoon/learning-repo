import unittest,sys;sys.path.insert(0,"scripts");from lib.finance import *
class T(unittest.TestCase):
 def test_all(self):
  self.assertAlmostEqual(cagr(100,200,10),2**.1-1); self.assertEqual(safe_div(1,0),None); self.assertEqual(has_negative_ebit_year([1,-1]),True)
