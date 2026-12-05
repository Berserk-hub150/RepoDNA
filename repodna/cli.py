import argparse
import ast
from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import sys
import tokenize

SKIP={".git",".venv","venv","node_modules","__pycache__","build","dist",".tox",".mypy_cache"}
MAX_BYTES=512*1024

def digest(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()

class Normalize(ast.NodeTransformer):
    def __init__(self): self.names={}
    def name(self,x):
        if x not in self.names: self.names[x]="id"+str(len(self.names))
        return self.names[x]
    def visit_Name(self,node):
        node.id=self.name(node.id); return node
    def visit_arg(self,node):
        node.arg=self.name(node.arg); return self.generic_visit(node)
    def visit_FunctionDef(self,node):
        node.name=self.name(node.name); return self.generic_visit(node)
    visit_AsyncFunctionDef=visit_FunctionDef

def fingerprint(node):
    # Reparse a copy so the visitor cannot mutate the original source AST.
    import copy
    canonical=Normalize().visit(copy.deepcopy(node))
    return digest(ast.dump(canonical,include_attributes=False))

class Collector(ast.NodeVisitor):
    def __init__(self,source,path):
        self.source=source; self.path=path; self.scope=[]; self.functions=[]; self.imports=set()
    def visit_ClassDef(self,node):
        self.scope.append(node.name); self.generic_visit(node); self.scope.pop()
    def visit_FunctionDef(self,node):
        name=".".join(self.scope+[node.name])
        segment=ast.get_source_segment(self.source,node) or ""
        self.functions.append({"file":self.path,"name":name,"line":node.lineno,
                               "source_sha256":digest(segment),"ast_sha256":fingerprint(node)})
        self.scope.append(node.name); self.generic_visit(node); self.scope.pop()
    visit_AsyncFunctionDef=visit_FunctionDef
    def visit_Import(self,node):
        self.imports.update(x.name.split(".")[0] for x in node.names)
    def visit_ImportFrom(self,node):
        if node.module and node.level==0: self.imports.add(node.module.split(".")[0])

def scan(root,max_files=2000,max_functions=20000):
    root=Path(root)
    if not root.is_dir(): raise ValueError(f"Not a directory: {root}")
    functions=[]; imports=set(); skipped=[]; scanned=0; considered=0; limited=False
    for directory,dirs,files in os.walk(root,followlinks=False):
        dirs[:]=sorted(d for d in dirs if d not in SKIP and not d.startswith(".") and not (Path(directory)/d).is_symlink())
        for name in sorted(files):
            if not name.endswith(".py"): continue
            path=Path(directory)/name
            if path.is_symlink() or not path.is_file(): continue
            if considered>=max_files or len(functions)>=max_functions:
                limited=True; break
            considered+=1; rel=path.relative_to(root).as_posix()
            try:
                if path.stat().st_size>MAX_BYTES:
                    skipped.append({"file":rel,"reason":"size_limit"}); continue
                with tokenize.open(path) as f: source=f.read(MAX_BYTES+1)
                if len(source)>MAX_BYTES:
                    skipped.append({"file":rel,"reason":"size_limit"}); continue
                tree=ast.parse(source,filename=rel)
                visitor=Collector(source,rel); visitor.visit(tree)
                room=max_functions-len(functions)
                functions.extend(visitor.functions[:room]); imports.update(visitor.imports); scanned+=1
                if len(visitor.functions)>room: limited=True; break
            except (OSError,SyntaxError,UnicodeError,ValueError,RecursionError) as e:
                skipped.append({"file":rel,"reason":type(e).__name__})
        if limited: break
    return {"functions":functions,"imports":sorted(imports),"files_scanned":scanned,
            "skipped":skipped,"limited":limited,"complete":not limited and not skipped}

def compare(left,right):
    a=defaultdict(list); b=defaultdict(list)
    for f in left["functions"]: a[f["ast_sha256"]].append(f)
    for f in right["functions"]: b[f["ast_sha256"]].append(f)
    shared=sorted(a.keys() & b.keys())
    groups=[]
    for key in shared:
        exact=sorted({x["source_sha256"] for x in a[key]} & {x["source_sha256"] for x in b[key]})
        groups.append({"ast_sha256":key,"left":a[key],"right":b[key],"shared_exact_source_hashes":exact})
    union=a.keys()|b.keys()
    ai=set(left["imports"]); bi=set(right["imports"])
    return {"schema_version":1,"complete":left["complete"] and right["complete"],
            "left_summary":{k:v for k,v in left.items() if k!="functions"},
            "right_summary":{k:v for k,v in right.items() if k!="functions"},
            "left_function_count":len(left["functions"]),"right_function_count":len(right["functions"]),
            "shared_fingerprint_count":len(shared),"fingerprint_jaccard":len(shared)/len(union) if union else None,
            "left_only_fingerprint_count":len(a.keys()-b.keys()),"right_only_fingerprint_count":len(b.keys()-a.keys()),
            "imports":{"shared":sorted(ai&bi),"left_only":sorted(ai-bi),"right_only":sorted(bi-ai)},
            "matches":groups}

def main(argv=None):
    p=argparse.ArgumentParser(description="Compare structural fingerprints of two Python directories")
    p.add_argument("left",type=Path); p.add_argument("right",type=Path)
    p.add_argument("--max-files",type=int,default=2000); p.add_argument("--max-functions",type=int,default=20000)
    p.add_argument("--out",type=Path,default=Path("dna.json"))
    a=p.parse_args(argv)
    if a.max_files<1 or a.max_functions<1: p.error("positive limits required")
    try:
        r=compare(scan(a.left,a.max_files,a.max_functions),scan(a.right,a.max_files,a.max_functions))
        a.out.write_text(json.dumps(r,indent=2)+"\n",encoding="utf-8")
        print(f"Shared fingerprints: {r['shared_fingerprint_count']} | complete: {r['complete']} | {a.out}")
        return 0 if r["complete"] else 1
    except (OSError,ValueError,RecursionError) as e:
        print("repodna:",e,file=sys.stderr); return 2
