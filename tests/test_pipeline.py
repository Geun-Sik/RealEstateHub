import unittest
from app.pipeline import decode_page, normalize
base={"dealYear":"2026","dealMonth":"12","dealDay":"8","dealAmount":"80,000","excluUseAr":"84.5","sggCd":"11110","aptNm":"test","cdealType":"","cdealDay":""}
class Test(unittest.TestCase):
 def test_normalize(self):
    v=normalize(base,"11110","202612"); self.assertEqual(v[2],80000); self.assertFalse(v[-2])
 def test_cancel(self):
    v=normalize(dict(base,cdealType="O",cdealDay="26.12.09"),"11110","202612"); self.assertTrue(v[-2])
 def test_region(self):
    with self.assertRaises(ValueError): normalize(base,"11140","202612")
 def test_gateway(self):
    with self.assertRaises(ValueError): decode_page(b'<response><header><resultCode>30</resultCode></header></response>')
 def test_empty(self):
    self.assertEqual(decode_page(b'<response><header><resultCode>000</resultCode></header><body><items/><totalCount>0</totalCount></body></response>'),(0,[]))
