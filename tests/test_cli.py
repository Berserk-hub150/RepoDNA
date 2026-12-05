import ast
import tempfile
import unittest
from pathlib import Path
from repodna.cli import fingerprint,scan,compare,main
class Tests(unittest.TestCase):
    def fp(self,text): return fingerprint(ast.parse(text).body[0])
    def test_rename(self):
        self.assertEqual(self.fp("def add(x,y): return x+y"),self.fp("def other(a,b): return a+b"))
    def test_operator(self):
        self.assertNotEqual(self.fp("def f(x,y): return x+y"),self.fp("def f(x,y): return x-y"))
    def test_literals(self):
        self.assertNotEqual(self.fp("def f(): return 1"),self.fp("def f(): return 2"))
    def test_repeated_names(self):
        self.assertNotEqual(self.fp("def f(a,b): return a+a"),self.fp("def f(a,b): return a+b"))
    def test_scan_compare(self):
        with tempfile.TemporaryDirectory() as d:
            a=Path(d)/"a"; b=Path(d)/"b"; a.mkdir(); b.mkdir()
            (a/"a.py").write_text("import json\ndef f(x): return x+1\n")
            (b/"b.py").write_text("import os\ndef g(y): return y+1\n")
            (a/".venv").mkdir(); (a/".venv"/"skip.py").write_text("def skip(): pass")
            r=compare(scan(a),scan(b)); self.assertEqual(r["shared_fingerprint_count"],1)
            self.assertEqual(r["matches"][0]["shared_exact_source_hashes"],[])
            self.assertEqual(r["imports"]["left_only"],["json"])
            self.assertEqual(r["left_function_count"],1)
            self.assertEqual(main([str(a),str(b),"--out",str(Path(d)/"out.json")]),0)
    def test_incomplete(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); (root/"bad.py").write_text("def ???")
            self.assertFalse(scan(root)["complete"])
    def test_empty(self):
        with tempfile.TemporaryDirectory() as d:
            a=scan(Path(d)); self.assertIsNone(compare(a,a)["fingerprint_jaccard"])
    def test_file_limit(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for x in ("a","b"): (root/(x+".py")).write_text("def f(): pass")
            self.assertTrue(scan(root,max_files=1)["limited"])
