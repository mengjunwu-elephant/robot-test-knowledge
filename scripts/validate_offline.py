import argparse, ast, hashlib, json, re
from pathlib import Path
from skill_files import MANIFEST, PUBLIC, checked_worktree, read_policy
ROOT=Path(__file__).resolve().parents[1]
def validate(root=ROOT,sources=False):
 errors=[];checks=0;version=None
 try:
  marketplace=json.loads((root/'.cursor-plugin/marketplace.json').read_text(encoding='utf-8'))
  cursor=json.loads((root/'.cursor-plugin/plugin.json').read_text(encoding='utf-8'))
  portable=json.loads((root/'plugin.json').read_text(encoding='utf-8'))
  checks+=6
  version=portable['version']
  if not isinstance(version,str) or not re.fullmatch(r'\d+\.\d+\.\d+',version):errors.append('invalid plugin version')
  if marketplace['plugins'][0]['source']!='.':errors.append('Cursor marketplace must resolve repository root')
  if marketplace['plugins'][0]['name']!=cursor['name'] or cursor['name']!=portable['name']:errors.append('Cursor plugin name mismatch')
  if cursor['version']!=portable['version']:errors.append('Cursor plugin version mismatch')
  if cursor['skills']!='./skills/':errors.append('Cursor must reuse canonical skills directory')
  if len(marketplace['plugins'])!=1:errors.append('unexpected Cursor marketplace entries')
 except (OSError,ValueError,KeyError,IndexError,TypeError) as e:
  errors.append('invalid Cursor manifest: '+str(e))
 required=['standards','fundamentals','skills','templates','scripts','projects','README.md','CHANGELOG.md','AGENTS.md','docs/方案总文档.md','docs/项目交接文档.md']
 for p in required:
  checks+=1
  if not (root/p).exists():errors.append('missing '+p)
 for p in (root/'scripts').glob('*.py'):
  checks+=1
  try:ast.parse(p.read_text(encoding='utf-8'))
  except SyntaxError as e:errors.append(str(e))
 expected_names=set(PUBLIC)
 checks+=1
 try:checked_worktree(root)
 except (ValueError,OSError) as error:errors.append(str(error))
 for base in [root/'skills',root/'.agents/skills']:
  checks+=1
  if not base.exists() or {p.name for p in base.iterdir() if p.is_dir() and p.name!='__pycache__'}!=expected_names:errors.append('unexpected skill set '+str(base.relative_to(root)))
 def files(base):return {p.relative_to(base).as_posix() for p in base.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.suffix!='.pyc'}
 checks+=1
 source_files=files(root/'skills');mirror_files=files(root/'.agents/skills')
 for name in sorted(mirror_files-source_files):errors.append('extra mirror file '+name)
 for name in sorted(source_files-mirror_files):errors.append('missing mirror file '+name)
 for name in sorted(expected_names):
  folder=root/'skills'/name;manifest=folder/'SKILL.md'
  if not manifest.is_file():errors.append('missing skill '+name);continue
  text=manifest.read_text(encoding='utf-8')
  checks+=1
  if not re.match(r'---\nname: '+name+r'\ndescription: .+\n---\n',text):errors.append('invalid frontmatter '+name)
  checks+=3
  if re.findall(r'本技能随 v([0-9.]+) 分发',text)!=[version]:errors.append('skill version mismatch '+name)
  prompt=folder/'agents/openai.yaml'
  if not prompt.is_file() or re.findall(r'^\s*default_prompt:.*?\$([\w-]+)',prompt.read_text(encoding='utf-8'),re.M)!=[name]:
   errors.append('wrong skill prompt '+name)
  if name=='report-generation' and '(internal/test-item-collection/INTERNAL.md)' not in text:errors.append('missing collection entry link')
  for p in folder.rglob('*'):
   if p.is_file() and '__pycache__' not in p.parts and p.suffix!='.pyc':
    checks+=1;relative=p.relative_to(root/'skills');copy=root/'.agents/skills'/relative
    if not copy.exists() or copy.read_bytes()!=p.read_bytes():errors.append('mirror mismatch '+str(relative))
    if p.suffix=='.py':
     try:ast.parse(p.read_text(encoding='utf-8'))
     except SyntaxError as e:errors.append(str(e))
  for link in re.findall(r'\]\(([^)]+)\)',text):
   if '://' not in link and not (folder/link).exists():errors.append('broken skill reference '+link)
 # The installed skill copies must follow the canonical public rule sources.
 try:
  policy=read_policy((root/MANIFEST).read_bytes())
  copies=policy['rule_copies']
  required={'team-rules.md':{name+'/references/team-rules.md' for name in PUBLIC},
            'testing-contract.md':{'pytest-generation/references/automation-contract.md'},
            'report-rules.md':{'report-generation/references/report-rules.md'},
            'collection-rules.md':{'report-generation/internal/test-item-collection/references/collection-rules.md'}}
  if {key:set(value) for key,value in copies.items()}!=required:errors.append('rule mapping mismatch')
  for source,targets in required.items():
   for target in targets:
    checks+=1
    if (root/'standards'/source).read_bytes()!=(root/'skills'/target).read_bytes():errors.append('canonical rule mismatch '+target)
  internal=root/'skills/report-generation/internal/test-item-collection'
  checks+=1
  if (internal/'references/team-rules.md').exists() or '(../../references/team-rules.md)' not in (internal/'INTERNAL.md').read_text(encoding='utf-8'):
   errors.append('internal collection must use the public team rules')
 except (OSError,ValueError,KeyError,TypeError,AttributeError) as error:
  errors.append('rule check failed '+str(error))
 if sources:
  data=json.loads((root/'projects/source-manifest.json').read_text(encoding='utf-8'))
  for item in data['files']:
   p=Path(data['roots'][item['project']])/item['path'];checks+=1
   if not p.exists() or hashlib.sha256(p.read_bytes()).hexdigest()!=item['sha256']:errors.append('source drift '+item['project']+'/'+item['path'])
 return {'passed':not errors,'checks':checks,'errors':errors,'scope':'static files only; no source project imports, collection, hardware or network'}
if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('--sources',action='store_true');args=parser.parse_args()
 result=validate(sources=args.sources);(ROOT/'offline-validation.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
 print(json.dumps(result,ensure_ascii=False));raise SystemExit(0 if result['passed'] else 1)
