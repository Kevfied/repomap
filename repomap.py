#!/usr/bin/env python3
"""
RepoMap — point at any codebase, get one interactive HTML file.

  python repomap.py <path> [-o map.html]

Zero dependencies, zero upload. Multi-language dependency analysis,
dead-file detection, cycle detection, git-churn hotspots, LLM token meter.
"""
import os, re, sys, json, html, subprocess, argparse, time
from collections import defaultdict

IGNORE_DIRS = {'.git','node_modules','dist','build','target','out','.next','.nuxt',
  '__pycache__','.venv','venv','env','.idea','.vscode','coverage','.cache','bin','obj',
  '.turbo','.parcel-cache','vendor','Pods','DerivedData','.dart_tool','.gradle'}
IGNORE_EXT = {'.png','.jpg','.jpeg','.gif','.ico','.svg','.webp','.woff','.woff2','.ttf','.eot',
  '.zip','.gz','.tar','.rar','.7z','.exe','.dll','.so','.dylib','.sys','.pyc','.class','.o','.a',
  '.lock','.pdf','.mp3','.mp4','.wav','.mov','.db','.sqlite','.jar','.map','.min.js','.tsbuildinfo',
  '.ico','.icns','.vsix','.pak','.dat','.bin','.wasm'}
LANG = {
  '.py':'Python','.js':'JavaScript','.mjs':'JavaScript','.cjs':'JavaScript',
  '.ts':'TypeScript','.tsx':'TypeScript','.jsx':'JavaScript','.vue':'Vue','.svelte':'Svelte',
  '.rs':'Rust','.go':'Go','.java':'Java','.kt':'Kotlin','.cs':'C#','.c':'C','.h':'C/C++',
  '.cpp':'C++','.cc':'C++','.hpp':'C++','.css':'CSS','.scss':'CSS','.less':'CSS',
  '.html':'HTML','.md':'Markdown','.json':'JSON','.yaml':'YAML','.yml':'YAML','.toml':'TOML',
  '.xml':'XML','.sql':'SQL','.sh':'Shell','.bat':'Batch','.ps1':'PowerShell','.rb':'Ruby',
  '.php':'PHP','.swift':'Swift','.lua':'Lua','.r':'R','.dart':'Dart','.ex':'Elixir',
  '.zig':'Zig','.m':'Obj-C','.gradle':'Gradle','.env':'Config','.ini':'Config','.cfg':'Config',
  '.txt':'Text','.spec':'Spec','.properties':'Config'}
CODE_EXT = {'.py','.js','.mjs','.cjs','.ts','.tsx','.jsx','.vue','.svelte','.rs','.go',
  '.java','.kt','.cs','.c','.h','.cpp','.cc','.hpp','.rb','.php','.swift','.lua','.dart',
  '.ex','.zig','.m','.css','.scss','.less','.html'}
ENTRY_NAMES = {'main','index','app','mod','lib','__init__','__main__','manage','server',
  'cli','run','start','entry','boot','application','program','build','setup','conftest'}
ENTRY_DIRS = ('test','tests','spec','__tests__','examples','scripts','docs','.github')

# ---------- language import parsers ----------
RE = {
 'py': [
   (re.compile(r'^\s*from\s+(\.*[\w\.]+)\s+import'), 'pyfrom'),
   (re.compile(r'^\s*import\s+([\w\.]+)'), 'pyimp')],
 'js': [
   (re.compile(r'''import\s+(?:[\w\*\{\},\s]+\s+from\s+)?['"]([^'"]+)['"]'''), 'js'),
   (re.compile(r'''(?:require|import)\s*\(\s*['"]([^'"]+)['"]'''), 'js'),
   (re.compile(r'''export\s+[\w\*\{\},\s]+\s+from\s+['"]([^'"]+)['"]'''), 'js')],
 'rs': [
   (re.compile(r'^\s*(?:pub\s+)?mod\s+(\w+)\s*;'), 'rsmod'),
   (re.compile(r'^\s*use\s+([\w:]+)'), 'rsuse')],
 'go': [
   (re.compile(r'"([a-zA-Z0-9_\./-]+)"'), 'go')],
 'c': [
   (re.compile(r'#\s*include\s*["<]([^">]+)[">]'), 'c')],
 'java': [
   (re.compile(r'^\s*import\s+(?:static\s+)?([\w\.]+(?:\.\*)?)'), 'java')],
 'css': [
   (re.compile(r'@import\s+["\']([^"\']+)["\']'), 'js')],
}
JS_EXTS = ['.ts','.tsx','.js','.jsx','.mjs','.cjs','.vue','.svelte','.json','.css','.scss','.less']
PY_RE, JS_RE, RS_MOD, RS_USE, C_INC = 'py','js','rs','rs','c'

def file_imports(path, ext, text):
    """Return raw import specifiers found in a file."""
    kinds = []
    if ext=='.py': kinds.append('py')
    if ext in ('.js','.mjs','.cjs','.ts','.tsx','.jsx','.vue','.svelte'): kinds.append('js')
    if ext=='.rs': kinds.append('rs')
    if ext=='.go': kinds.append('go')
    if ext in ('.c','.h','.cpp','.cc','.hpp'): kinds.append('c')
    if ext=='.java' or ext=='.kt': kinds.append('java')
    if ext in ('.css','.scss','.less'): kinds.append('css')
    out=[]
    # whole-text patterns catch multi-line statements (import {\n a,b \n} from 'x')
    if 'js' in kinds:
        for rgx,_ in RE['js']:
            for m in rgx.finditer(text):
                out.append(('js',m.group(1).split('?')[0]))
        kinds.remove('js')
    for line in text.splitlines():
        if len(line)>500: continue
        for k in kinds:
            for rgx,_ in RE[k]:
                m=rgx.match(line) or rgx.search(line)
                if m: out.append((k,m.group(1)))
    return out

def norm(p):
    import posixpath
    return posixpath.normpath(p.replace('\\','/')).lstrip('./')

class Resolver:
    def __init__(self, root, files):
        self.root = root
        self.by_path = set(norm(f['path']) for f in files)
        self.dirs = defaultdict(list)
        for f in files:
            p = norm(f['path']); d = p.rsplit('/',1)[0] if '/' in p else ''
            self.dirs[d].append(p)
        self.roots = ['','src','app','lib','pkg','cmd','src/main/java','src-tauri/src']
        self.go_mod = None
        self.go_replaces = {}
        gomod = os.path.join(root,'go.mod')
        if os.path.exists(gomod):
            for l in open(gomod,encoding='utf-8',errors='ignore'):
                l = l.strip()
                if l.startswith('module '): self.go_mod = l.split()[1].strip(); continue
                # Parse replace directives: replace old => new
                if l.startswith('replace '):
                    parts = l[len('replace '):].split('=>')
                    if len(parts) == 2:
                        old = parts[0].strip().split()[0]
                        new = parts[1].strip().split()[0]
                        self.go_replaces[old] = new
        # python package roots = every dir (files may import relative to any)
        self.src_ts = os.path.exists(os.path.join(root,'tsconfig.json'))
        self.crate_root = self.find_up(root,'Cargo.toml')
    def find_up(self,root,name):
        for cand in ('src-tauri','src','.'):
            if os.path.exists(os.path.join(root,cand,name)): return norm(cand)+'/'
        return ''
    def try_path(self,cand,exts):
        cand = norm(cand)
        if cand in self.by_path: return cand
        for e in exts:
            if cand+e in self.by_path: return cand+e
            if cand+'/index'+e in self.by_path: return cand+'/index'+e
            if cand+'/__init__'+e in self.by_path: return cand+'/__init__'+e
            if cand+'/mod'+e in self.by_path: return cand+'/mod'+e
        return None
    def resolve(self,fpath,kind,spec):
        """Return internal repo path the specifier resolves to, else None."""
        fdir = fpath.rsplit('/',1)[0] if '/' in fpath else ''
        if kind=='js' or kind=='css':
            if not (spec.startswith('.') or spec.startswith('/') or spec.startswith('@/') or spec.startswith('~/') or spec.startswith('src/')):
                return None  # bare package = external
            if spec.startswith(('@/','~/')): spec='src/'+spec[2:]
            if spec.startswith('src/'):
                r=self.try_path(spec,JS_EXTS); return r
            base = fdir+'/' if fdir else ''
            return self.try_path(base+spec.lstrip('/'),JS_EXTS)
        if kind=='py':
            dots = len(spec)-len(spec.lstrip('.'))
            mod = spec.lstrip('.')
            rel_dir = fdir
            for _ in range(max(0,dots-1)):
                rel_dir = rel_dir.rsplit('/',1)[0] if '/' in rel_dir else ''
            parts = mod.split('.') if mod else []
            cand = ('/'.join([rel_dir]+parts) if rel_dir else '/'.join(parts))
            r = self.try_path(cand,['.py'])
            if r: return r
            for base in self.roots:
                r = self.try_path('/'.join([base]+parts) if base else '/'.join(parts),['.py'])
                if r: return r
            # last segment may be a name inside the module
            if len(parts)>1:
                for base in [rel_dir]+self.roots:
                    c = ('/'.join([base]+parts[:-1]) if base else '/'.join(parts[:-1]))
                    for e in ('.py',):
                        if c+'/'+parts[-1]+e in self.by_path: return c+'/'+parts[-1]+e
            return None
        if kind=='rs':
            if spec.startswith('crate::'):
                spec2 = spec[7:].replace('::','/')
                base = self.crate_root or ''
                r = self.try_path(base+spec2,['.rs'])
                if r: return r
            seg = spec.replace('::','/')
            base = fdir+'/' if fdir else ''
            return self.try_path(base+seg,['.rs']) or self.try_path(base+seg+'/main',[])
        if kind=='rsmod':
            base = fdir+'/' if fdir else ''
            return self.try_path(base+spec,['.rs'])
        if kind=='go':
            # Local relative imports: ./foo or ../foo
            if spec.startswith('./') or spec.startswith('../'):
                base = fdir+'/' if fdir else ''
                target = norm(base + spec)
                hits = [p for p in self.by_path if p.startswith(target) and p.endswith('.go')]
                if hits:
                    return hits[:30]
                # Try as directory
                hits = [p for dd,pp in self.dirs.items() if dd == target or dd.startswith(target+'/') for p in pp if p.endswith('.go')]
                return hits[:30] if hits else None
            # Apply replace directives
            for old, new in self.go_replaces.items():
                if spec.startswith(old):
                    spec = new + spec[len(old):]
                    break
            if self.go_mod and spec.startswith(self.go_mod+'/'):
                target = spec[len(self.go_mod)+1:]
                # Check vendor/ first
                vendor_target = 'vendor/' + target
                hits = [p for p in self.dirs.get(vendor_target,[]) if p.endswith('.go')]
                if hits:
                    return hits
                hits = [p for p in self.dirs.get(target,[]) if p.endswith('.go')]
                return hits if hits else None
            # Vendor directory lookup
            vendor_spec = 'vendor/' + spec
            hits = [p for p in self.dirs.get(vendor_spec,[]) if p.endswith('.go')]
            if hits:
                return hits
            if '/' in spec:
                d = spec.rsplit('/',1)[-1]
                hits = [p for dd,pp in self.dirs.items() if (dd.endswith('/'+d) or dd==d or dd.endswith('/vendor/'+d)) for p in pp if p.endswith('.go')]
                return hits[:30] if hits else None
            return None
        if kind=='c':
            base = fdir+'/' if fdir else ''
            r = self.try_path(base+spec,[])
            if r: return r
            for b in self.roots+['include','headers']:
                r = self.try_path(b+'/'+spec if b else spec,[])
                if r: return r
            return None
        if kind=='java':
            # Handle wildcard imports: com.foo.* -> all files in package dir
            if spec.endswith('.*'):
                pkg = spec[:-2].replace('.','/')
                for b in self.roots+['src/main/java','src']:
                    d = (b+'/'+pkg) if b else pkg
                    d = norm(d)
                    hits = [p for p in self.by_path if p.startswith(d+'/') and (p.endswith('.java') or p.endswith('.kt')) and '/' not in p[len(d)+1:]]
                    if hits:
                        return hits[:50]
                return None
            # Handle static imports: com.foo.Bar.method -> resolve to com/foo/Bar.java
            parts = spec.split('.')
            if len(parts) > 2:
                # Try resolving as class file (drop trailing member name)
                for candidate in (spec, '.'.join(parts[:-1])):
                    p = candidate.replace('.','/')
                    for b in self.roots+['src/main/java','src']:
                        r = self.try_path(b+'/'+p if b else p,['.java','.kt'])
                        if r: return r
            # Standard import
            p = spec.replace('.','/')
            for b in self.roots+['src/main/java','src']:
                r = self.try_path(b+'/'+p if b else p,['.java','.kt'])
                if r: return r
            return None
        return None

# ---------- Tarjan SCC for cycle detection ----------
def scc(nodes, adj):
    idx={}; low={}; on=set(); st=[]; res=[]; cnt=[0]
    sys.setrecursionlimit(100000)
    def strong(v):
        idx[v]=low[v]=cnt[0]; cnt[0]+=1; st.append(v); on.add(v)
        for w in adj.get(v,()):
            if w not in idx:
                strong(w); low[v]=min(low[v],low[w])
            elif w in on:
                low[v]=min(low[v],idx[w])
        if low[v]==idx[v]:
            comp=[]
            while True:
                w=st.pop(); on.discard(w); comp.append(w)
                if w==v: break
            if len(comp)>1: res.append(comp)
    for n in nodes:
        if n not in idx: strong(n)
    return res

def count_loc(path):
    try:
        n=0
        with open(path,'rb') as f:
            for _ in f: n+=1
        return n
    except OSError: return 0

def git_stats(root):
    """One-pass git log -> {relpath: [last_ts, commit_count]}"""
    out={}
    try:
        p = subprocess.run(['git','log','--format=@%ct','--name-only','--no-renames'],
            cwd=root,capture_output=True,text=True,encoding='utf-8',errors='ignore',timeout=120)
        if p.returncode!=0: return out
        ts=None
        for line in p.stdout.splitlines():
            line=line.strip()
            if line.startswith('@'): ts=int(line[1:]); continue
            if not line: continue
            rp = norm(line)
            if rp in out:
                out[rp][1]+=1
            else:
                out[rp]=[ts or 0,1]
    except Exception: pass
    return out

TEMPLATE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'template.html')
def load_template():
    if not os.path.exists(TEMPLATE_PATH):
        sys.exit('template.html not found next to repomap.py — keep both files together.')
    return open(TEMPLATE_PATH, encoding='utf-8').read()

def analyze(root):
    root = os.path.abspath(root)
    files=[]
    for dp,dn,fn in os.walk(root):
        dn[:] = [d for d in dn if d not in IGNORE_DIRS and not d.startswith('.')]
        for name in fn:
            ext = os.path.splitext(name)[1].lower()
            if ext in IGNORE_EXT or ext=='.': continue
            fp = os.path.join(dp,name)
            try:
                rel = norm(os.path.relpath(fp,root))
                sz=os.path.getsize(fp)
            except (OSError,ValueError): continue
            if sz>2_000_000: continue
            files.append({'path':rel,'abspath':fp,'ext':ext,
                'lang':LANG.get(ext,'Other'),'sz':sz,
                'loc':0,'ts':0,'ch':0,'tok':0,'dead':False})
    g = git_stats(root)
    for f in files:
        f['loc']=count_loc(f['abspath'])
        f['tok']=f['sz']/4.0
        if f['path'] in g:
            f['ts'],f['ch']=g[f['path']][0],g[f['path']][1]
        else:
            try:f['ts']=os.path.getmtime(f['abspath'])
            except OSError:f['ts']=0
    res=Resolver(root,files)
    edges=set()
    for f in files:
        if f['ext'] not in CODE_EXT: continue
        try:
            with open(f['abspath'],encoding='utf-8',errors='ignore') as fh:
                text=fh.read()
        except OSError: continue
        for kind,spec in file_imports(f['path'],f['ext'],text):
            r=res.resolve(f['path'],kind,spec)
            if r is None: continue
            targets = r if isinstance(r,list) else [r]
            for t in targets:
                if t!=f['path']: edges.add((f['path'],t))
    # graph metrics
    adj=defaultdict(set); rev=defaultdict(set)
    for a,b in edges: adj[a].add(b); rev[b].add(a)
    paths=[f['path'] for f in files]
    comps=scc(paths,adj)
    # orphans: code files nobody imports and that import nothing, not entrypoints
    for f in files:
        name=f['path'].rsplit('/',1)[-1].lower()
        stem=name.split('.')[0]
        parts=set(f['path'].split('/'))
        if f['ext'] in CODE_EXT and f['ext'] not in ('.html',) and \
           not rev[f['path']] and not adj[f['path']] and stem not in ENTRY_NAMES \
           and 'config' not in name and not (parts & set(ENTRY_DIRS)):
            f['dead']=True
    for f in files: f.pop('abspath',None)
    return files,sorted(edges),comps

def snapshot(root,exclude=None):
    snap={}
    for dp,dn,fn in os.walk(root):
        dn[:] = [d for d in dn if d not in IGNORE_DIRS and not d.startswith('.')]
        for name in fn:
            fp=os.path.join(dp,name)
            if exclude and os.path.abspath(fp)==exclude: continue
            try: snap[fp]=os.path.getmtime(fp)
            except OSError: pass
    return snap

def build(root,out):
    files,edges,cycles=analyze(root)
    name=os.path.basename(os.path.abspath(root))
    title=f'RepoMap — {name}'
    sub=f'{name} · generated locally, nothing uploaded'
    htmlout=(load_template().replace('__TITLE__',html.escape(title))
        .replace('__SUB__',html.escape(sub))
        .replace('__DATA__',json.dumps({'files':files,'edges':[list(e) for e in edges],
            'cycles':[list(c) for c in cycles]})))
    with open(out,'w',encoding='utf-8') as f: f.write(htmlout)
    print(f'{len(files)} files · {len(edges)} deps · {len(cycles)} cycles · '
          f'{sum(1 for f in files if f["dead"])} orphans -> {out}')

def main():
    ap=argparse.ArgumentParser(description='RepoMap — one-file codebase atlas')
    ap.add_argument('path'); ap.add_argument('-o','--out',default='repomap.html')
    ap.add_argument('--watch',action='store_true',
        help='regenerate the map whenever repo files change')
    a=ap.parse_args()
    build(a.path,a.out)
    if not a.watch: return
    outabs=os.path.abspath(a.out)
    snap=snapshot(a.path,outabs)
    print('watching for changes — Ctrl+C to stop')
    try:
        while True:
            time.sleep(2)
            now=snapshot(a.path,outabs)
            if now!=snap:
                snap=now
                print('change detected, regenerating...')
                build(a.path,a.out)
    except KeyboardInterrupt: pass

if __name__=='__main__': main()
