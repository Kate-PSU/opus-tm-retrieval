"""Genre-aware TM expansion and optional source-document retrieval.
No MT-generated translations: GIMP gettext entries and OPUS pairs.
"""
import argparse
import ast
import csv
import difflib
import hashlib
import heapq
import html
import io
import json
import re
import unicodedata
import zipfile
from collections import Counter, defaultdict
from itertools import zip_longest
from pathlib import Path
from urllib.request import urlopen
from xml.etree import ElementTree as ET

LANG = '{http://www.w3.org/XML/1998/namespace}lang'
BAD_XML = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]')
PLACEHOLDER = re.compile(r'(?<!%)%\s*(?:L\s*)?[1-9][0-9]*|\$[1-9][0-9]*')


def normalize(s):
    s = BAD_XML.sub('', unicodedata.normalize('NFC', html.unescape(s)))
    return re.sub(r'\s+', ' ', re.sub(r'</?[A-Za-z][^>]*>', ' ', s)).strip()


def pair_id(s, t):
    return hashlib.sha256(json.dumps([s,t], ensure_ascii=False, separators=(',',':')).encode()).hexdigest()[:20]


def valid(s, t):
    return bool(s and t and len(s)<=1500 and len(t)<=2000
                and .3<=len(t)/len(s)<=3.5 and re.search('[A-Za-z]',s)
                and re.search('[А-Яа-яЁё]',t) and not PLACEHOLDER.search(s+' '+t)
                and not re.search(r'@@image|https?://',s+' '+t))


def download(meta, path):
    if not path.exists():
        with urlopen(meta['url'], timeout=90) as response:
            data=response.read()
        if hashlib.sha256(data).hexdigest()!=meta['sha256']:
            raise ValueError('Source snapshot changed: '+meta['url'])
        path.write_bytes(data)
    if hashlib.sha256(path.read_bytes()).hexdigest()!=meta['sha256']:
        raise ValueError('Checksum mismatch: '+str(path))
    return path


def po_entries(path):
    for entry in re.split(r'\n\s*\n',path.read_text(encoding='utf8')):
        if re.search(r'^#,.*\bfuzzy\b|^#~',entry,re.M) or 'msgid_plural' in entry:
            continue
        values={}; field=None
        for line in entry.splitlines():
            match=re.match(r'^(msgid|msgstr|msgctxt)\s+(".*")$',line)
            if match:
                field=match[1]; values[field]=ast.literal_eval(match[2])
            elif line.startswith('"') and field:
                values[field]+=ast.literal_eval(line)
            else:
                field=None
        source,target=values.get('msgid',''),values.get('msgstr','')
        if source and target and not source.startswith('@@image:') and source!='translator-credits':
            yield source,target


def opus_pairs(path):
    with zipfile.ZipFile(path) as archive:
        en=next(n for n in archive.namelist() if n.endswith('.en'))
        ru=next(n for n in archive.namelist() if n.endswith('.ru'))
        with io.TextIOWrapper(archive.open(en),encoding='utf8') as a,io.TextIOWrapper(archive.open(ru),encoding='utf8') as b:
            for i,(s,t) in enumerate(zip_longest(a,b),1):
                if s is None or t is None:raise ValueError('Parallel files differ in length')
                yield i,normalize(s),normalize(t)


def split_sentences(s):
    return [x.strip() for x in re.split(r'(?<=[.!?])\s+(?=[A-ZА-ЯЁ])',s) if x.strip()]


def tokens(text):
    return tuple(re.findall(r"\w+|[^\w\s]",text.casefold()))


def ngrams(t):
    return set(zip(t,t[1:],t[2:])) | (set(zip(t,t[1:])) if len(t)<7 else set())


def write_csv(path, rows, fields):
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)


def document_search(document, archives, output):
    from docx import Document
    d=Document(document)
    queries=[(i,j,s) for i,p in enumerate(d.paragraphs,1)
             for j,s in enumerate(split_sentences(p.text),1)]
    keys=[tokens(q[2]) for q in queries]
    inv=defaultdict(set);exact=defaultdict(set)
    for i,key in enumerate(keys):
        exact[key].add(i)
        if len(key)>=5:
            for gram in ngrams(key):inv[gram].add(i)
    top=defaultdict(list); serial=0
    for corpus,path in archives.items():
        for line,original_source,original_target in opus_pairs(path):
            if not valid(original_source,original_target):continue
            variants=[(original_source,original_target,0)]
            a,b=split_sentences(original_source),split_sentences(original_target)
            if len(a)==len(b)>1 and all(valid(x,y) and len(x.split())>=3 and len(y.split())>=3 for x,y in zip(a,b)):
                variants.extend((x,y,i) for i,(x,y) in enumerate(zip(a,b),1))
            for s,t,part in variants:
                st=tokens(s)
                matches=Counter(q for gram in ngrams(st) for q in inv.get(gram,()))
                matches.update({q:10000 for q in exact.get(st,())})
                for q,overlap in matches.items():
                    if overlap<2 or not .5<=len(st)/len(keys[q])<=2:continue
                    ratio=difflib.SequenceMatcher(None,keys[q],st,autojunk=False).ratio()
                    if ratio<.75:continue
                    serial+=1
                    row=dict(query_id=q+1,paragraph=queries[q][0],query=queries[q][2],source=s,target=t,
                             corpus=corpus,line=line,part=part,id=pair_id(s,t),score=ratio,normalized_exact=int(st==keys[q]),
                             decision='hold',target_override='')
                    heap=top[q]
                    if len(heap)<4:heapq.heappush(heap,(ratio,serial,row))
                    elif ratio>heap[0][0]:heapq.heapreplace(heap,(ratio,serial,row))
    rows=[r for q,h in sorted(top.items()) for _,_,r in sorted(h,reverse=True)]
    fields=['query_id','paragraph','query','source','target','corpus','line','part','id','score','normalized_exact','decision','target_override']
    write_csv(output,rows,fields)
    return dict(queries=len(queries),covered=len(top),normalized_exact=sum(any(r['normalized_exact'] for _,_,r in h) for h in top.values()),candidates=len(rows))


def build(base, manifest, output, query=None, include_splits=False, include_target_review=False, cache=None, reviewed_candidates=None):
    cfg=json.loads(Path(manifest).read_text())
    out=Path(output);out.mkdir(parents=True,exist_ok=True)
    cache=Path(cache) if cache else out/'cache';cache.mkdir(parents=True,exist_ok=True)
    rows=[];counts=Counter()
    for unit in ET.parse(base).findall('./body/tu'):
        variants={v.get(LANG):v.findtext('seg') for v in unit.findall('tuv')}
        if pair_id(variants['en'],variants['ru']) in {r['id'] for r in cfg.get('baseline_exclusions',[])}:continue
        rows.append(dict(source=variants['en'],target=variants['ru'],corpus='reviewed_baseline',location=unit.get('tuid'),kind='reviewed'))
    for module,meta in cfg['gimp_sources'].items():
        p=download(meta,cache/(module+'.po'))
        for s,t in po_entries(p):
            s,t=normalize(s),normalize(t)
            if not valid(s,t):continue
            rows.append(dict(source=s,target=t,corpus='GIMP-help-3.0',location=module,kind='po_entry'))
            if include_splits:
                a,b=split_sentences(s),split_sentences(t)
                if len(a)==len(b)>1 and all(valid(x,y) and len(x.split())>=3 and len(y.split())>=3 for x,y in zip(a,b)):
                    rows.extend(dict(source=x,target=y,corpus='GIMP-help-3.0',location=module,kind='sentence_split_candidate') for x,y in zip(a,b))
    selections=cfg['selected_opus']+(cfg['selected_target_review'] if include_target_review else [])
    by_corpus=defaultdict(dict)
    for r in selections:by_corpus[r['corpus']][(r['line'],r.get('part',0))]=r['id']
    archives={}
    for corpus,selected in by_corpus.items():
        path=download(cfg['opus_sources'][corpus],cache/(corpus+'.zip'));archives[corpus]=path
        seen=set()
        line_numbers={key[0] for key in selected}
        for line,s,t in opus_pairs(path):
            if line not in line_numbers:continue
            variants=[(s,t,0)]
            a,b=split_sentences(s),split_sentences(t)
            if len(a)==len(b)>1:
                variants.extend((x,y,i) for i,(x,y) in enumerate(zip(a,b),1))
            for x,y,part in variants:
                key=(line,part)
                if key not in selected:continue
                if pair_id(x,y)!=selected[key]:raise ValueError(f'Selected pair changed: {corpus}:{line}:{part}')
                if valid(x,y):
                    rows.append(dict(source=x,target=y,corpus=corpus,location=f'{line}:{part}',kind='selected_opus'))
                seen.add(key)
            if len(seen)==len(selected):break
        if seen!=set(selected):raise ValueError('Missing selected line')
    if reviewed_candidates:
        manual_targets={}
        with Path(reviewed_candidates).open(encoding='utf-8-sig',newline='') as stream:
            for row in csv.DictReader(stream):
                if row['decision'] not in ('accept','hold','reject'):
                    raise ValueError('Invalid candidate decision')
                if row['decision']!='accept':continue
                if pair_id(row['source'],row['target'])!=row['id']:
                    raise ValueError('Original candidate text or ID changed: '+row['id'])
                target=row.get('target_override','').strip() or row['target']
                if not valid(row['source'],target):
                    raise ValueError('Invalid manually corrected candidate: '+row['id'])
                if row['source'] in manual_targets and manual_targets[row['source']]!=target:
                    raise ValueError('Conflicting manual targets for one source: '+row['id'])
                manual_targets[row['source']]=target
                rows.append(dict(source=row['source'],target=target,corpus=row['corpus'],
                                 location=f"{row['line']}:{row.get('part','0')}",kind='document_reviewed'))
    # Preserve original alternatives for review; one exact source string is exported for Plaia.
    # Direct translated entries take precedence over heuristic sentence splits.
    rows.sort(key=lambda r:0 if r['kind']=='document_reviewed' else (2 if r['kind']=='sentence_split_candidate' else 1))
    unique=set(); exported=[];audit=[]
    for r in rows:
        source=r['source']
        if not source or not r['target']:continue
        status='alternative' if source in unique else 'accept'
        audit.append(dict(id=pair_id(source,r['target']),**r,decision=status))
        if status=='alternative':continue
        unique.add(source);exported.append(r);counts[r['kind']]+=1
    tmx=ET.Element('tmx',version='1.4')
    ET.SubElement(tmx,'header',creationtool='OPUS-TM-Expansion',creationtoolversion='1.0',segtype='sentence',
                  attrib={'o-tmf':'TMX'},adminlang='en',srclang='en',datatype='PlainText')
    body=ET.SubElement(tmx,'body')
    for i,r in enumerate(exported,1):
        tu=ET.SubElement(body,'tu',tuid=str(i))
        for key in ('corpus','location','kind'):ET.SubElement(tu,'prop',type=key).text=str(r[key])
        for lang,key in [('en','source'),('ru','target')]:
            ET.SubElement(ET.SubElement(tu,'tuv',attrib={LANG:lang}),'seg').text=r[key]
    path=out/'expanded_image_processing_en_ru.tmx'
    ET.indent(tmx,space='  '); ET.ElementTree(tmx).write(path,encoding='utf-8',xml_declaration=True)
    units=ET.parse(path).findall('./body/tu')
    assert len(units)==len(exported)==len(unique)
    assert [(u.findall('tuv')[0].findtext('seg'),u.findall('tuv')[1].findtext('seg')) for u in units]==[(r['source'],r['target']) for r in exported]
    write_csv(out/'expanded_review.csv',audit,['id','source','target','corpus','location','kind','decision'])
    result=dict(exported=len(exported),by_kind=dict(counts),include_splits=include_splits,include_target_review=include_target_review,
                sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    if query:
        source_archives={c:download(cfg['opus_sources'][c],cache/(c+'.zip')) for c in cfg['baseline_corpora']}
        result['document_search']=document_search(query,source_archives,out/'document_candidates.csv')
    (out/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))
    return path


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('base');parser.add_argument('manifest');parser.add_argument('output')
    parser.add_argument('--query');parser.add_argument('--include-splits',action='store_true')
    parser.add_argument('--include-target-review',action='store_true');parser.add_argument('--cache');parser.add_argument('--reviewed-candidates')
    a=parser.parse_args()
    build(a.base,a.manifest,a.output,a.query,a.include_splits,a.include_target_review,a.cache,a.reviewed_candidates)
