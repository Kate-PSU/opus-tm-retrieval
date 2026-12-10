"""Offline retrieval proxy for a DOCX; scores are not Plaia match percentages."""
import argparse
import difflib
import json
from xml.etree import ElementTree as ET
from docx import Document
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.neighbors import NearestNeighbors
from expand_tm import split_sentences


def evaluate(tmx, document):
    queries=[(p.style.name,s) for p in Document(document).paragraphs for s in split_sentences(p.text)]
    sources=[u.findtext('tuv/seg') for u in ET.parse(tmx).findall('./body/tu')]
    if not queries or not sources:
        raise ValueError('Both document and memory must contain text')
    vector=TfidfVectorizer(analyzer='char_wb',ngram_range=(2,4),lowercase=True)
    matrix=vector.fit_transform(sources)
    index=NearestNeighbors(n_neighbors=min(10,len(sources)),metric='cosine',algorithm='brute').fit(matrix)
    _,hits=index.kneighbors(vector.transform([s for _,s in queries]))
    scores=[max(difflib.SequenceMatcher(None,s.casefold(),sources[i].casefold(),autojunk=False).ratio()
                for i in row) for (_,s),row in zip(queries,hits)]
    exact=set(sources)
    return dict(units=len(sources),queries=len(queries),exact=sum(s in exact for _,s in queries),
                exact_headings=sum(style.startswith('Heading') and s in exact for style,s in queries),
                approx_70=sum(x>=.7 for x in scores),approx_80=sum(x>=.8 for x in scores))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tmx');parser.add_argument('docx')
    args=parser.parse_args()
    print(json.dumps(evaluate(args.tmx,args.docx),indent=2))
