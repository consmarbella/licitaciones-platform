"""Extracción local con evidencia. Ninguna línea equivale a una validación comercial."""
import re, unicodedata, json
import pymupdf as fitz,docx,openpyxl
from pathlib import Path
def limpio(s):return ' '.join(str(s or '').split())
def norm(s):return unicodedata.normalize('NFKD',limpio(s)).encode('ascii','ignore').decode().lower()
def num(s):
    m=re.fullmatch(r'(\d{1,6})(?:[,.]0+)?\s*(?:unidad(?:es)?|unid\.?|ud|un|u|packs?|cajas?|kits?|pares?)?',norm(s))
    return int(m[1]) if m and int(m[1])>0 else None
def fila(n,q,e,ref):
    return dict(producto=limpio(n)[:220],cantidad=q,requisito=limpio(e)[:2000],origen=ref)
def tabla(rows,ref):
    rows=[[limpio(x) for x in row] for row in rows]
    col=None
    for i,r in enumerate(rows):
        a=[x for x in dict.fromkeys(r) if x]
        if not a:continue
        if norm(a[0]) in ('caracteristicas','producto','descripcion') and len(a)==2 and any(norm(limpio(x))=='cantidad' for row in rows[i+1:] for x in row) and norm(a[1])!='cantidad':
            qs={num(x) for row in rows[i+1:] if any(norm(k)=='cantidad' for k in row) for x in row if num(x)}
            if qs:
                yield fila(a[1],next(iter(qs)) if len(qs)==1 else None,' '.join(' '.join(dict.fromkeys(x)) for x in rows),ref)
                return
        cols=[j for j,x in enumerate(r) if re.fullmatch(r'(?:\(a\) )?(?:cantidad(?: solicitada| requerida)?|cant\.?|qty|n° unidades)',norm(x))]
        if cols:
            col=cols[0];continue
        if col is None:continue
        q=num(r[col]) if col<len(r) else None
        if not q:
            ns=[num(x) for x in a if num(x)]
            if not ns:continue
            if len(ns)==1:q=ns[0]
            elif len(ns)==2 and ns[0]==1 and any(norm(k)=='item' for row in rows[:i] for k in row):q=ns[-1]
        words=[x for x in a if len(x)>3 and re.search('[a-z]',norm(x)) and not num(x) and norm(x) not in ('unidad','unidades','total','precio unitario','valor neto','subtotal','valor unitario','caja')]
        if words and (q or any(num(x) for x in a)):yield fila(words[0],q,' '.join(a),ref+' fila '+str(i+1))
def documentos(p):
    if p.suffix=='.pdf':
        with fitz.open(p) as pdf:
            for j,pag in enumerate(pdf):
                for i,t in enumerate(pag.find_tables().tables):
                    yield t.extract(),f'{p.name} p. {j+1} tabla {i+1}'
    elif p.suffix=='.docx':
        for j,t in enumerate(docx.Document(p).tables):
            yield [[c.text for c in r.cells] for r in t.rows],f'{p.name} tabla {j+1}'
    elif p.suffix=='.xlsx':
        book=openpyxl.load_workbook(p,read_only=True,keep_links=False)
        try:
            for sheet in book:
                if (sheet.max_row or 0)>10000 or (sheet.max_column or 0)>200:raise ValueError('Hoja excesiva')
                yield list(sheet.values),p.name+' '+sheet.title
        finally:book.close()
def extraer_lineas(folder,titulo,archivos):
    out=[];issues=[];textos=[]
    for a in archivos:
        p=folder/a['archivo']; txt=p.with_suffix(p.suffix+'.txt')
        s=txt.read_text(encoding='utf8') if txt.exists() else ''
        if not s.strip():continue
        textos.append(s)
        if a.get('alertas') and not s.strip():continue
        try:
            items=[l for t,ref in documentos(p) for l in tabla(t,ref)]
        except Exception as e:
            items=[];issues.append('Tabla sin interpretar '+p.name+' '+str(e)[:90])
        if not items:
            for m in re.finditer(r'(?im)^\s*(?:adquisici[oó]n de )?(\d{1,5})\s+((?:kits?|packs?|unidad(?:es)? de|cajas? de|pares de)\s+[^\n]{3,95})',s):
                items.append(fila(m[2].strip(': '),int(m[1]),s[m.start():m.end()+800],p.name+' texto'))
        out.extend(items)
    if not out:
        issues.append('Sin desglose seguro. Búsqueda preliminar por título')
        out=[fila(re.sub(r'(?i)\badquisici[oó]n\s*(?:de\b)?','',titulo),None,' '.join(textos)[:800],'título')]
    unicos={}
    for x in out:
        key=re.sub(r"\bde ","",norm(x["producto"]).strip(": "))
        k=(key,x['cantidad'],norm(x['requisito'])[:140])
        if any(k[0]==b[0] and k[1]==b[1] and (x['origen'].endswith('texto') or b[2]==k[2]) for b in unicos):
            issues.append('Posible repetición documental. Comprobar cantidades antes de sumar');continue
        unicos[k]=x
    return list(unicos.values()),list(dict.fromkeys(issues))
def consulta(x):
    nombre=re.split(r'(?i)\bo similar\b|\bo equivalente\b|\bsegún\b|\bpara (?:el|la)\b',x['producto'])[0]
    spec=x['requisito']
    # Solo se envían palabras de producto, nunca los archivos o el texto íntegro.
    if re.search(r'@|https?:|\b(?:rut|correo|domicilio|contacto|tel[eé]fono|representante)\b|\d{7,}',nombre,re.I):return ''
    base=' '.join(re.findall(r'[\w./-]+',nombre)[:10])
    extras=re.findall(r'\b(?:[A-Za-z]{2,8}-[A-Za-z0-9]*\d[A-Za-z0-9-]*|\d[\d.,]*\s*(?:litros|pulgadas|GB|TB|mm|cm|W|kW|kg|teclas|dB|ml)|USB|antiderrame|inalámbrico|alámbrico|CMYK|acero inoxidable)\b',spec,re.I)
    if all(k in norm(spec) for k in ['cyan','magenta','amarillo','negro']):extras.insert(0,'CMYK')
    for token in dict.fromkeys(extras):
        if re.match('GTI-',token,re.I): continue
        if norm(token) not in norm(base) and len(base)<100:base+=' '+token
    return base.strip()[:130]
