"""Búsqueda por línea y lectura conservadora de fichas públicas de tiendas chilenas."""
import re,json,html,time,hashlib
from decimal import Decimal,InvalidOperation
from urllib.parse import urlparse,urlencode,parse_qs,unquote
from datetime import datetime
from zoneinfo import ZoneInfo
from lineas import consulta, norm, extraer_lineas
def fecha():return datetime.now(ZoneInfo('America/Santiago'))
def google(q):return 'https://www.google.cl/search?'+urlencode({'q':q+' precio comprar Chile site:cl','hl':'es','gl':'cl'})
def tienda(url):
    u=urlparse(url);h=u.hostname or ''
    return u.scheme=='https' and not u.username and h.endswith('.cl') and not re.search(r'(?:^|\.)(google|gob|mercadopublico|chilecompra|licitacionesdechile|edu)\.cl$',h) and not u.path.lower().endswith(('.pdf','.zip','.doc','.exe'))
def objetos(j):
    if isinstance(j,list):
        for v in j:yield from objetos(v)
    if isinstance(j,dict):
        if 'Product' in str(j.get('@type','')).split('/')[-1] and j.get('name'):yield j
        for k in ('@graph','mainEntity'):
            if k in j:yield from objetos(j[k])
def clave(s):return re.sub('[^a-z0-9]','',norm(s))
def tokens(s):
    return {v.rstrip('s') for v in re.findall(r'[a-z]{3,}',norm(s)) if v not in ('para','con','del','los','las','por','tipo','unidades','segun','unidad','debe','solicita','compra','adquisicion','calidad','similar','caracteristicas','mas','una','que','como','requiere','equivalente')}
def evaluar(q,titulo,txt,schemas):
    aviso=[]; precio=None; stock=None
    productos=[obj for j in schemas for obj in objetos(j) if clave(obj['name'])==clave(titulo)]
    ofertas=[]
    for obj in productos:
        of=obj.get('offers',[])
        ofertas.extend(of if isinstance(of,list) else [of])
    ofertas=[x for x in ofertas if isinstance(x,dict)]
    pset=set();agotado=False
    for of in ofertas:
        if re.search('outofstock|soldout|discontinued|preorder|backorder',str(of.get('availability')),re.I):agotado=True
        if of.get('priceCurrency')!='CLP':
            if of.get('priceCurrency'):aviso.append('Moneda distinta de CLP')
            continue
        try:
            p=Decimal(str(of['price']))
            if p.is_finite() and p==int(p) and 0<p<10**9:pset.add(int(p))
        except (InvalidOperation,ValueError,KeyError):pass
    body=txt.split(titulo,1)[-1] if titulo else txt
    body=re.split(r'productos relacionados|también te puede|recomendados|otros clientes',body,flags=re.I)[0][:6000]
    screen=body[:1100]
    visible={int((a or b).replace('.','')) for a,b in re.findall(r'(?im)^[ \t\xa0]*(?:\$[ \xa0]*([\d.]+)|([\d.]+)[ \xa0]*\$)[ \t\xa0]*(?:CLP|IVA incluido|\+ IVA)?[ \t\xa0]*$',screen) if re.fullmatch(r'\d{1,3}(?:\.\d{3})+|\d{3,8}',a or b)}
    if len(visible|pset)==1:precio=next(iter(visible|pset))
    else:aviso.append('Precio ausente o múltiple')
    if not pset and 'clp' not in screen.lower():aviso.append('Confirmar moneda CLP')
    if re.search(r'(?i)sin stock|agotad[oa]|no disponible|fuera de stock',body) or agotado:stock=0
    else:
        ns={int(a or b) for a,b in re.findall(r'(?i)(?:\b(?:en stock|stock disponible|stock)\s*:?\s*(\d+)\b|\b(\d+)\s*(?:unidades? )?disponibles?\b)',body)}
        if len(ns)==1:stock=ns.pop()
    required=tokens(q);found=tokens(titulo)
    if not (required&found)-{'pack','set','kit','caja','unidad'}:aviso.append('Título sin coincidencia')
    if re.search(r'\b(funda|repuesto|adaptador|carcasa|protector|soporte|cable|accesorio)\b',norm(titulo)) and not re.search(r'\b(funda|repuesto|adaptador|carcasa|protector|soporte|cable|accesorio)\b',norm(q)):aviso.append('Posible accesorio')
    if re.search(r'\b(pack|kit|set|caja)\b',norm(q)) and not re.search(r'\b(pack|kit|set|caja|combo)\b',norm(titulo)):aviso.append('Formato de venta sin confirmar')
    forced=re.findall(r'\b(?:[A-Za-z]{2,9}-[A-Za-z0-9]*\d[A-Za-z0-9-]*|\d[\d.,]*\s*(?:litros|pulgadas|GB|TB|mm|cm|W|kW|kg|teclas|dB|ml)|USB|antiderrame|CMYK)\b',q,re.I)
    combined=clave(titulo+' '+body)
    for token in forced:
        if token=='CMYK' and any(c in combined for c in ('ncmy','bkcmy','negrocyanmagentaamarillo')):continue
        if token[0].isdigit():
            ok=re.search(r'(?<![0-9])'+re.escape(clave(token))+r'(?![0-9])',re.sub(r'(?<=\d)[., ](?=\d)|(?<=\d) +(?=[a-z])','',norm(titulo+' '+body)))
        else:ok=clave(token) in combined
        if not ok:aviso.append('Falta acreditar '+token)
    iva='neto' if re.search(r'\+\s*iva|sin iva|más iva',screen,re.I) else ('incluido' if re.search(r'iva incluido|incluye iva',screen,re.I) else 'pendiente')
    if re.search(r'\binalambrico',norm(titulo)) and 'alambrico' in tokens(q):aviso.append('Conexión distinta')
    if not ofertas and not re.search('agregar al carrito|añadir al carrito|comprar ahora|añadir al carro',txt,re.I):aviso.append('Ficha de venta sin confirmar')
    if not precio:aviso.append('Precio no verificable')
    return dict(titulo=titulo,precio=precio,stock=stock,iva=iva,alertas=aviso,coincidencia=sorted(found&required))
class Motor:
    def __init__(self,ctx,root):
        self.ctx=ctx;self.root=root;self.cache={};self.paginas={};self.bloqueo=''
        (root/'fuentes').mkdir(exist_ok=True)
    def buscar(self,q):
        if q in self.cache:return self.cache[q]
        if self.bloqueo:raise RuntimeError(self.bloqueo)
        p=self.ctx.new_page()
        try:
            resp=p.goto(google(q),wait_until='domcontentloaded',timeout=40000)
            def interrumpida():
                b=p.locator('body').inner_text(timeout=8000)
                return ('/sorry/' in p.url or 'consent.google' in p.url or (resp and resp.status in (403,429)) or re.search(r'tráfico inusual|unusual traffic|no soy un robot|antes de ir a google',b,re.I))
            if not interrumpida():
                try:p.locator('a h3').first.wait_for(timeout=10000)
                except Exception:pass
            if interrumpida():
                self.bloqueo='Google requiere intervención. Búsqueda automática pausada, enlaces manuales disponibles'
                raise RuntimeError(self.bloqueo)
            urls=[]
            for href in p.locator('a:has(h3)').evaluate_all('els=>els.map(e=>e.href)'):
                u=urlparse(href)
                if u.path=='/url' and 'google.' in (u.hostname or ''):href=parse_qs(u.query).get('q',[''])[0]
                if tienda(href) and href not in urls:urls.append(href)
            self.cache[q]=urls[:6]
            return self.cache[q]
        finally:p.close()
    def visitar(self,url,q):
        if url not in self.paginas:
            p=self.ctx.new_page()
            try:
                res=p.goto(url,wait_until='domcontentloaded',timeout=30000)
                if not res or not res.ok or not tienda(p.url):raise ValueError('Acceso fallido o redirección fuera de Chile')
                titulo=p.locator('h1:visible').first.inner_text(timeout=8000).strip()
                if not titulo:raise ValueError('Título vacío')
                try:p.get_by_text(re.compile(r'\$\s*\d|\d\s*\$')).first.wait_for(timeout=4000)
                except Exception:pass
                txt=p.locator('body').inner_text(timeout=8000)
                esquemas=[]
                for raw in p.locator('script[type="application/ld+json"]').all_text_contents():
                    try:esquemas.append(json.loads(raw))
                    except ValueError:pass
                ref='fuentes/'+hashlib.sha256(url.encode()).hexdigest()[:20]+'.txt'
                ahora=fecha().isoformat()
                (self.root/ref).write_text(ahora+'\n'+p.url+'\n'+txt[:50000]+'\n'+json.dumps(esquemas,ensure_ascii=False)[:80000],encoding='utf8')
                self.paginas[url]=(titulo,txt,esquemas,p.url,ref,ahora)
            finally:p.close()
        titulo,txt,esquemas,dest,ref,ahora=self.paginas[url]
        return dict(evaluar(q,titulo,txt,esquemas),url=dest,ref=ref,hora=ahora)
    def cotizar(self,linea,cierre):
        q=consulta(linea);linea.update(consulta=q,enlace=google(q) if q else '',ofertas=[],errores=[])
        if not q:linea['errores'].append('Revisar texto antes de buscar');return
        if fecha()>=cierre:linea['errores'].append('Vencida');return
        try:urls=self.buscar(q)
        except Exception as e:linea['errores'].append(str(e)[:160]);return
        if not urls and len(q.split())>5:
            corta=' '.join(q.split()[:5])
            linea['alternativa']=corta
            try:urls=self.buscar(corta)
            except Exception as e:linea['errores'].append(str(e)[:160]);return
        if not urls:linea['errores'].append('Sin enlaces de tiendas .cl verificables')
        for u in urls:
            if fecha()>=cierre:linea['errores'].append('Vencida');break
            try:
                r=self.visitar(u,q)
                if r['stock']==0:r['alertas'].append('Agotado')
                elif r['stock'] is None:r['alertas'].append('Stock sin cantidad')
                elif not linea['cantidad']:r['alertas'].append('Cantidad pendiente')
                elif r['stock']<linea['cantidad']:r['alertas'].append('Stock insuficiente')
                if r['precio'] and linea['cantidad'] and not r['alertas']:
                    r['subtotal_condicional']=round(r['precio']*linea['cantidad']*(1.19 if r['iva']=='neto' else 1))
                linea['ofertas'].append(r)
            except Exception as e:linea['errores'].append((urlparse(u).hostname or '')+' · '+str(e).splitlines()[0][:100])

def pesos(n):return '$'+format(round(n),',').replace(',','.') if n is not None else '—'
def vista(v,b):
    esc=html.escape
    ls=v.get('lineas',[])
    if not ls:return ''
    out=['<h3>Proveedores por producto</h3>']
    total=0; completas=0;usados=set()
    for x in ls:
        q=x.get('consulta') or consulta(x)
        out.append('<section style="border-top:1px solid #ccd9dd;padding:10px 0"><b>'+str(x.get('cantidad') or '?')+' × '+esc(x['producto'])+'</b><br><small>'+esc(x['origen'])+'</small>')
        if q:out.append('<p><a target="_blank" rel="noreferrer" href="'+esc(google(q))+'">Buscar en Google Chile · '+esc(q)+'</a></p>')
        out.append('<details><summary>Ver requisito extraído</summary>'+esc(x['requisito'])+'</details>')
        if 'ofertas' not in x:out.append('Pendiente de búsqueda')
        choices=[]
        for r in x.get('ofertas',[]):
            alertas=' · '.join(r['alertas']) or 'Revisar equivalencia y presentación'
            out.append('<p><a target="_blank" rel="noreferrer" href="'+esc(r['url'])+'">'+esc(r['titulo'][:130])+'</a> · '+esc(urlparse(r['url']).hostname or '')+'<br>'+pesos(r['precio'])+' · IVA '+r['iva']+' · stock '+str(r['stock'] if r['stock'] is not None else 'sin confirmar')+' · <a href="'+esc(r['ref'])+'">Evidencia</a><br>'+esc(alertas)+'</p>')
            if r.get('subtotal_condicional'):choices.append((r['subtotal_condicional'],r['url']))
        if choices:
            sub,link=min(choices)
            out.append('<p>Subtotal preliminar más bajo '+pesos(sub)+' antes de recargos, sujeto a presentación e IVA.</p>')
            if link not in usados:total+=sub;completas+=1;usados.add(link)
            else:out.append('Misma ficha para varias líneas. Revisar stock agregado.')
        for e in x.get('errores',[]):out.append('<small>'+esc(e)+'</small><br>')
        out.append('</section>')
    out.append(f'<p>{completas}/{len(ls)} líneas detectadas con precio y cantidad comparables. La cobertura del anexo requiere revisión.</p>')
    if completas==len(ls) and b and not v.get('alertas') and not any(d.get('alertas') for d in v.get('archivos',[])):
        oferta=b*98//100
        costo=round(total*1.018)
        out.append('<p>Escenario condicionado a que el precio final incluya IVA, los formatos coincidan y no falten líneas. Oferta al 98% '+pesos(oferta)+' · compra con recargo 1,8% '+pesos(costo)+' · saldo para flete y otros costos con meta del 20% '+pesos(oferta*.8-costo)+'.</p>')
    return ''.join(out)
