import os
BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(BASE, '..', '..'))
RAW = os.environ.get('KPI_DIR', os.path.join(ROOT, 'data', '800xA', 'brutos'))
WORK = os.path.join(ROOT, 'data', '800xA', 'processado')
os.makedirs(WORK, exist_ok=True)
import openpyxl, glob, re, pandas as pd, sys, os
rows=[]; summ=[]; toc=[]
for f in sorted(glob.glob(os.path.join(RAW, '*.xlsx'))):
    client=re.search(r'Cliente_(\w+?)_-',f).group(1)
    wb=openpyxl.load_workbook(f,read_only=True)
    for ws in wb.worksheets:
        if ws.title=='Export Information':
            for r in ws.iter_rows(values_only=True):
                if r and len(r)>4 and r[1] and str(r[1]).endswith('.zip'): summ.append((client,r[1],r[2],r[3],r[4]))
            continue
        it=ws.iter_rows(values_only=True)
        data=list(it)
        if ws.title=='Table of content':
            hdr=list(data[1])
            for r in data[2:]:
                toc.append([client]+list(r[1:17]))
            continue
        kpi=None;kres=None;hi=None
        for i,r in enumerate(data[:15]):
            if r and len(r)>1 and isinstance(r[1],str):
                if r[1].startswith('KPI:'): kpi=r[1][4:].strip()
                if r[1].startswith('Result:'): kres=r[1][7:].strip()
            if r and 'Result' in r and 'Device' in r: hi=i;break
        if hi is None:
            rows.append(dict(client=client,sheet=ws.title,kpi=kpi,kpi_result=kres,device=None,result=None)); continue
        hdr=[str(h) if h is not None else f'c{j}' for j,h in enumerate(data[hi])]
        for r in data[hi+1:]:
            if not r or all(x is None for x in r): continue
            d=dict(zip(hdr,r))
            rec=dict(client=client,sheet=ws.title,kpi=kpi,kpi_result=kres,device=d.get('Device'),result=d.get('Result'))
            rec['fields']={k:v for k,v in d.items() if k not in('R','Result','Device','c0') and v is not None}
            rows.append(rec)
df=pd.DataFrame(rows)
import pickle; pickle.dump(dict(df=df,summ=summ,toc=toc,tochdr=['client']+hdr[1:17] if False else None),open(os.path.join(WORK, 'raw.pkl'),'wb'))
print(df.groupby('client').agg(n=('kpi','size'),kpis=('kpi','nunique'),devs=('device','nunique')))
print(summ)
print(df.result.value_counts())
tocdf = pd.DataFrame(toc, columns=['client', 'L1', 'L2', 'L3', 'L4', 'L5', 'L6', 'KPI', 'R', 'KPI Result', 'Error', 'Warning',
                                   'Uncertain', 'Passed', 'Info', 'ToBeDone', 'Skipped'])
tocdf.to_pickle(os.path.join(WORK, 'toc.pkl'))
