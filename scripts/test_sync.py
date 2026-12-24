import hashlib, json, subprocess, tempfile
from pathlib import Path
from sync_skills import sync
from validate_offline import validate
ROOT=Path(__file__).resolve().parents[1]
def run():
 checks=[]
 with tempfile.TemporaryDirectory(prefix='robot-knowledge-') as tmp:
  root=Path(tmp);repo=root/'repo';repo.mkdir()
  import shutil
  shutil.copytree(ROOT/'skills',repo/'skills',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
  (repo/'packaging').mkdir()
  shutil.copyfile(ROOT/'packaging/skill-files.json',repo/'packaging/skill-files.json')
  def git(*args):return subprocess.check_output(['git','-C',str(repo),*args],stderr=subprocess.PIPE).decode().strip()
  git('init','-b','main');git('add','skills','packaging');git('-c','user.name=Offline Test','-c','user.email=offline@example.invalid','commit','-m','fixture')
  commit=git('rev-parse','HEAD');target=root/'target'
  sync(repo,commit,target);assert not target.exists();checks.append('dry run creates no files')
  result=sync(repo,commit,target,True)
  for name,digest in result['files'].items():assert hashlib.sha256((target/'.agents/skills'/name).read_bytes()).hexdigest()==digest
  checks.append('exact commit export and lock hashes')
  try:sync(repo,commit,target,True)
  except FileExistsError:checks.append('existing lock refuses overwrite')
  else:raise AssertionError('overwrite accepted')
  other=root/'conflict';(other/'.agents/skills/testcase-iteration').mkdir(parents=True)
  try:sync(repo,commit,other,True)
  except FileExistsError:checks.append('existing skill refuses overwrite before writes')
  else:raise AssertionError('skill conflict accepted')
  assert not (other/'.agents/skills/pytest-generation').exists()
  try:sync(repo,'main',root/'invalid',True)
  except ValueError:checks.append('floating branch refused')
  else:raise AssertionError('floating branch accepted')
  copy=root/'knowledge';shutil.copytree(ROOT,copy,ignore=shutil.ignore_patterns('.git','__pycache__'))
  f=copy/'.agents/skills/testcase-iteration/SKILL.md';f.write_text('changed',encoding='utf-8')
  assert not validate(copy)['passed'];checks.append('skill mirror drift detected')
  legacy=root/'legacy';legacy.mkdir();(legacy/'skills').mkdir()
  for name in ('testcase-iteration','pytest-generation'):
   shutil.copytree(ROOT/'skills'/name,legacy/'skills'/name,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
  def legacy_git(*args):return subprocess.check_output(['git','-C',str(legacy),*args],stderr=subprocess.PIPE).decode().strip()
  legacy_git('init','-b','main');legacy_git('add','skills');legacy_git('-c','user.name=Offline Test','-c','user.email=offline@example.invalid','commit','-m','legacy')
  legacy_commit=legacy_git('rev-parse','HEAD');legacy_target=root/'legacy-target'
  try:sync(legacy,legacy_commit,legacy_target,True)
  except ValueError:checks.append('unknown two-skill snapshot refused')
  else:raise AssertionError('unapproved legacy layout accepted')
  assert not legacy_target.exists()
  for i,name in enumerate(('extra.docx','extra.xlsx','run.log','note.tmp','missing')):
   if name=='missing':
    git('rm','skills/testcase-iteration/scripts/review_format.py')
   else:
    for prefix in ('skills','.agents/skills'):
     path=repo/prefix/'testcase-iteration'/name
     path.parent.mkdir(parents=True,exist_ok=True)
     path.write_bytes(b'')
     git('add',path.relative_to(repo).as_posix())
   git('-c','user.name=Offline Test','-c','user.email=offline@example.invalid','commit','-m','unexpected file')
   unsafe=git('rev-parse','HEAD')
   dest=root/('invalid'+str(i))
   for apply in (False,True):
    try:sync(repo,unsafe,dest,apply)
    except ValueError as error:assert (name if name!='missing' else 'review_format.py') in str(error)
    else:raise AssertionError('invalid manifest accepted')
    assert not dest.exists()
   git('checkout','--detach',commit)
   checks.append('preflight '+name)
  current=sync(ROOT,subprocess.check_output(['git','-C',str(ROOT),'rev-parse','HEAD'],stderr=subprocess.PIPE).decode().strip(),root/'current-preview')
  assert any(name.startswith('report-generation/') for name in current['files']);checks.append('current commit includes report skill')
  old='c6b7b490b8540056ff5b3abbbaa9ab4d93d12b4d'
  try:
   subprocess.check_output(['git','-C',str(ROOT),'rev-parse',old+'^{commit}'],stderr=subprocess.PIPE)
  except subprocess.CalledProcessError:
   checks.append('formal v0.8.6 commit unavailable in this checkout')
  else:
   old_result=sync(ROOT,old,root/'old-preview',True)
   assert any(name.startswith('testcase-iteration/') for name in old_result['files'])
   assert not any(name.startswith('report-generation/') for name in old_result['files'])
   checks.append('formal v0.8.6 commit export')
  tag='84541a5869ccae8e2f7b319270eb07b64ce2b1c0'
  if subprocess.run(['git','-C',str(ROOT),'cat-file','-e',tag],stderr=subprocess.PIPE).returncode==0:
   result=sync(ROOT,tag,root/'v091',True)
   assert len(result['files'])==60 and (root/'v091/.agents/skills/report-generation/SKILL.md').is_file()
   checks.append('formal v0.9.1 commit export')
  partial=root/'partial';partial.mkdir();(partial/'skills').mkdir()
  for name in ('testcase-iteration','pytest-generation'):
   shutil.copytree(ROOT/'skills'/name,partial/'skills'/name,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
  (partial/'skills'/'report-generation').mkdir()
  (partial/'skills'/'report-generation'/'references.md').write_text('partial',encoding='utf-8')
  def partial_git(*args):return subprocess.check_output(['git','-C',str(partial),*args],stderr=subprocess.PIPE).decode().strip()
  partial_git('init','-b','main');partial_git('add','skills');partial_git('-c','user.name=Offline Test','-c','user.email=offline@example.invalid','commit','-m','partial')
  partial_commit=partial_git('rev-parse','HEAD');partial_target=root/'partial-target'
  (partial_target/'.agents/skills/report-generation').mkdir(parents=True)
  (partial_target/'.agents/skills/report-generation'/'SKILL.md').write_text('existing',encoding='utf-8')
  try:sync(partial,partial_commit,partial_target,True)
  except ValueError:checks.append('incomplete report skill refused')
  else:raise AssertionError('incomplete report skill accepted')
  assert (partial_target/'.agents/skills/report-generation'/'SKILL.md').read_text(encoding='utf-8')=='existing'
  assert not (partial_target/'.agents/skills/report-generation'/'references.md').exists()
  assert not (partial_target/'knowledge.lock.json').exists()
 result={'passed':True,'checks':checks,'scope':'isolated temporary Git repository; no source project changes'}
 (ROOT/'sync-test-result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n');print(json.dumps(result))
if __name__=='__main__':run()
