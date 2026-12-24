"""Exercise the shipped OOXML assets using disposable copies only."""
import hashlib,sys,tempfile,unittest,zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

skill=Path(__file__).resolve().parents[1]/'skills/testcase-iteration'
sys.path.insert(0,str(skill/'scripts'))
import review_workbook as w
import review_format as f

td=skill/'assets/templates'
ns='{'+w.NS['m']+'}'
def modified(out,path, idx, changes, tag, merges=()):
 goal=out/(tag+'.xlsx')
 with zipfile.ZipFile(path) as src,zipfile.ZipFile(goal,'w',compression=zipfile.ZIP_DEFLATED) as dest:
  for name in src.namelist():
   content=src.read(name)
   if name==f'xl/worksheets/sheet{idx}.xml':
    sheet=ET.fromstring(content)
    for ref,txt in changes.items():
     c=sheet.find(f".//{ns}c[@r='{ref}']")
     if c is None:raise ValueError(ref)
     for x in list(c):c.remove(x)
     if txt is not None:
      if txt.startswith('='):
       c.attrib.pop('t',None)
       ET.SubElement(c,ns+'f').text=txt[1:]
       if txt=='=0':ET.SubElement(c,ns+'v').text='0'
      else:
       c.attrib['t']='inlineStr'
       ET.SubElement(ET.SubElement(c,ns+'is'),ns+'t').text=txt
    for merge in merges:
     ms=sheet.find(ns+'mergeCells')
     ET.SubElement(ms,ns+'mergeCell',ref=merge)
     ms.set('count',str(int(ms.get('count','0'))+1))
    content=ET.tostring(sheet,encoding='utf-8')
   dest.writestr(name,content)
 return goal

def examples(out):
 for cat,filename in w.TEMPLATES.items():
  path=td/filename
  for idx,(name,s) in enumerate(w.read_workbook(path).items(),1):
   if name in w.SKIP:continue
   row=3 if '实际结果' in [v for k,v in s['cells'].items() if w.xy(k)[0]==2] else 2
   content={'用例编号':'SIM-01','指令序号':'01','功能名称':'读取模式','测试接口':'read_mode','优先级':'P1',
            '测试目的':'检查模式回读','前置条件':'模拟器处于 idle','测试步骤':'1. 打开模拟器的配置页。\n2. 点击读取模式，核对返回值与日志。','预期结果':'显示 idle，日志记录本次读取',
            '所属模块':'配置','ROS 接口名称':'/mode','消息／服务／动作类型':'SimRead','接口名称':'读取模式','测试项':'循环读取','老化脚本逻辑':'每秒读取一次，共 10 次','预期结果／判定标准':'10 次均返回 idle'}
   vals={w.addr(row,w.xy(ref)[1]):content[label] for ref,label in s['cells'].items() if w.xy(ref)[0]==1 and label in w.REQUIRED_ROLES}
   vals.update({k:'模拟环境'+k for k,v in s['cells'].items() if v.endswith('（请改名）')})
   yield cat,name,modified(out,path,idx,vals,cat+str(idx))

class ShippedTemplates(unittest.TestCase):
 def test_design_roundtrip(self):
  with tempfile.TemporaryDirectory() as folder:
   hashes={p:hashlib.sha256(p.read_bytes()).digest() for p in td.glob('*.xlsx')}
   self.assertEqual(len(hashes),3)
   for original in hashes:
    sheets=w.read_workbook(original)
    self.assertIn('V1.1',sheets['测试需求与环境']['cells']['A2'])
    self.assertIn('沿用内容不填充',sheets['填写说明与示例']['cells']['C13'])
   probes=list(examples(Path(folder)))
   self.assertEqual(len(probes),11)
   for category,name,path in probes:
    with self.subTest(sheet=name,category=category):
     for result in [w.review(path,category,sheet_names=[name]),f.review(path,[name])]:
      self.assertEqual(result['issues'][:3],[])
      self.assertTrue(result['source_unchanged'] and result['scope_complete'])
   for path,h in hashes.items():self.assertEqual(hashlib.sha256(path.read_bytes()).digest(),h)

 def test_audit_replay(self):
  with tempfile.TemporaryDirectory() as folder:
   out=Path(folder)
   path=td/w.TEMPLATES['general']
   name='功能模块（复制后改名）'
   idx=list(w.read_workbook(path)).index(name)+1
   base={'A3':'CASE-001','B3':'配置','C3':'验证配置提示','D3':'P1','E3':'缺少配置','F3':'启动程序','G3':'提示缺少配置','H1':'模拟环境A','L1':'模拟环境B'}
   for nm,chg,merges in [
    ('valid',{'H3':'出现缺少配置提示','I3':'Pass'},[]),
    ('blank',{'I3':'Pass'},[]),
    ('passpending',{'H3':'待确认','I3':'Pass'},[]),
    ('failpending',{'H3':'缺少提示','I3':'Fail','K3':'待补充'},[]),
    ('merge_result',{'H3':'Pass','I3':None},['H3:I3']),
    ('merge_step',{'G3':None},['F3:G3']),
    ('merge_environments',{'H3':'Pass'},['H3:M3']),
    ('uncached',{'A4':'="CASE-002"','F4':'="查看日志"'},[]),
    ('cached_design',{'H4':'="非空"'},[]),
    ('cached_zero',{'H4':'=0'},[]),
    ('merge_rows',{'A4':'CASE-002','B4':'配置','C4':'检查日志','D4':'P1','E4':'缺少配置','F4':'查看日志','G4':'已记录日志'},['H3:H4'])]:
    with self.subTest(probe=nm):
     probe=modified(out,path,idx,{**base,**chg},nm,merges)
     r=w.review(probe,'general',mode='design' if nm.startswith('cached') else 'executed',sheet_names=[name])
     self.assertTrue(r['source_unchanged'])
     if nm in ('uncached','cached_design','cached_zero'):
      t=f.review(probe,[name])
      for result,scope in [(r,r['sheets'][0]),(t,t['coverage'][name])]:
       self.assertEqual(scope['candidate_rows'],[3,4])
       self.assertEqual(scope['unresolved_rows'],[4])
       self.assertEqual(scope['formula_cells'],list(chg))
       self.assertFalse(result['scope_complete'])
       self.assertTrue(result['source_unchanged'])
      self.assertEqual(t['coverage'][name]['last_row'],4)
      if nm=='cached_zero':self.assertEqual(w.read_workbook(probe)[name]['cells']['H4'],'0')
     else:self.assertEqual(r['static_checks_passed'],nm=='valid',r['issues'])
