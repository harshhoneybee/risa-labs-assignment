import unittest
from pilot import validate,evidence
class PilotTest(unittest.TestCase):
 def test_guardrails(self):
  p=validate(dict(control_n=1000,control_success=100,treatment_n=1000,treatment_success=250,spend=10000,visitors=200,cpa_cap=100,guardrails_ok=True,outcome='Attendance conversion'))
  e={'status':'Complete','pilot':p}
  r=evidence(e,'Scale candidate');self.assertAlmostEqual(r['delta'],.15);self.assertAlmostEqual(r['relative_lift'],1.5);self.assertEqual(r['assessment'],'Eligible for scale review')
  p['guardrails_ok']=False;self.assertEqual(evidence(e,'Scale candidate')['assessment'],'Change / guardrail review')
 def test_invalid_denominator(self):
  with self.assertRaises(ValueError):validate(dict(control_n=10,control_success=11,treatment_n=10,treatment_success=2,spend=100,visitors=1,cpa_cap=200))
 def test_blank(self):self.assertEqual(validate({}),{})
