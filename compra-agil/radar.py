from proveedores import Motor,vista,extraer_lineas
"""Compras publicadas en la RM. Solo lectura. Sin IA ni archivos de sesiones previas."""
import csv, re, sys, math, time, webbrowser
from pathlib import Path
from datetime import datetime, timedelta
from urllib.parse import urlencode,parse_qs,urlsplit
from zoneinfo import ZoneInfo
TZ=ZoneInfo('America/Santiago')
def control():
    destino=os.environ.get("RADAR_PANEL_DIR")
    if destino:
        while (Path(destino)/"pausa").exists():
            if (Path(destino)/"detener").exists(): raise InterruptedError("Detenida por el usuario")
            time.sleep(.4)
        if (Path(destino)/"detener").exists(): raise InterruptedError("Detenida por el usuario")

def ahora(): return datetime.now(TZ)
TODOS=False
def url(k,p):
    hoy=ahora().date()
    return 'https://buscador.mercadopublico.cl/compra-agil?'+urlencode(dict(date_from=hoy-timedelta(days=30),date_to=hoy,keywords=k,order_by='recent',page_number=p,region=13,status=2))
def en_rango(presupuesto):
    # El listado no lleva mínimo remoto para conservar ceros y presupuestos omitidos.
    return presupuesto is None or (presupuesto>=0 and (TODOS or presupuesto<=7000000))

def extraer(texto):
    for bloque in re.split(r'(?=\b\d+-\d+-COT\d+\b)',texto.replace('\xa0',' '))[1:]:
        m=re.search(r'([0-9]+-[0-9]+-COT[0-9]+)\s+(.+?)\s+Publicada\s+el.*?Finaliza\s+el\s*:?\s*(\d+/\d+/\d{4})\s+(\d+:\d+)(.*)',bloque,re.S)
        if not m: continue
        c,n,d,h,resto=m.groups()
        lineas=[x.strip() for x in resto.splitlines() if x.strip()]
        presupuesto=None
        if lineas and re.match(r'Presupuesto(?: estimado| disponible)?\b',lineas[0],re.I):
            mismo=re.sub(r'^Presupuesto(?: estimado| disponible)?\s*:?\s*','',lineas.pop(0),flags=re.I)
            if mismo:lineas.insert(0,mismo)
        if lineas and lineas[0]=='$' and len(lineas)>1:
            lineas.pop(0)
        if lineas:
            monto=re.fullmatch(r'(?:CLP\s*)?\$?\s*(\d{1,3}(?:\.\d{3})+|\d+)(?:,00)?(?:\s*CLP)?',lineas[0],re.I)
            if monto:
                presupuesto=int(monto[1].replace('.',''))
                lineas.pop(0)
            elif re.search(r'^(?:sin |no |por |reservad|confidencial|-|\$|N/A)',lineas[0],re.I):
                lineas.pop(0)
        o=lineas[0] if lineas else 'Por verificar'
        yield c,' '.join(n.split()),o,datetime.strptime(d+' '+h,'%d/%m/%Y %H:%M').replace(tzinfo=TZ),presupuesto
def guardar(path,rows):
    with open(path,'w',encoding='utf-8-sig',newline='') as fp:
        out=csv.writer(fp,delimiter=';')
        out.writerow(['Código','Adquisición','Organismo','Cierre Santiago','Presupuesto CLP','Oferta 98% CLP','Tope costo total con IVA y despacho para 20% CLP','Ficha oficial','Revisión'])
        for c,n,o,d,b in sorted(rows,key=lambda r:r[3]):
            oferta=b*98//100 if b else None
            nota='Revisar posible servicio o fabricación' if re.search('instalaci|servicio|confecci|arriendo|montaje',n,re.I) else 'Pendiente revisar anexos, stock y flete'
            if not b: nota=("Presupuesto sin informar" if b is None else "Presupuesto explícito de $0")+" · Sin cálculo de oferta"
            out.writerow([c,*[("'" if v.startswith(('=','+','-','@')) else '')+v for v in (n,o)],d.strftime('%Y-%m-%d %H:%M'),b,oferta,oferta*80//100 if oferta else None,'https://buscador.mercadopublico.cl/ficha?code='+c,nota])
import json, hashlib, html, traceback, shutil, zipfile, os
from ruta import paso,resumen
from playwright.sync_api import sync_playwright
import pymupdf as fitz
import docx
import openpyxl

BASE=Path(__file__).resolve().parent
FICHA='https://buscador.mercadopublico.cl/ficha?code='
COD=re.compile(r'\d+-\d+-COT\d+')
FILTRO=re.compile(r'\badquisici[oóò]n\b',re.I)
RIESGO=re.compile(r'\b(servicios?|instalaci[oó]n|arriendo|confecci[oó]n|montaje|mantenci[oó]n|fabricaci[oó]n)\b',re.I)
def escribir(p,d):
    t=p.with_suffix('.tmp')
    t.write_text(d,encoding='utf8')
    t.replace(p)

def paginas_doc(p,avisos):
    ext=p.suffix.lower()
    if p.stat().st_size>60000000: raise ValueError('Archivo mayor de 60 MB')
    if ext=='.pdf':
        if b'%PDF-' not in p.read_bytes()[:1024]: raise ValueError('Contenido diferente de PDF')
        with fitz.open(p) as pdf:
            if pdf.needs_pass or not len(pdf): raise ValueError('PDF vacío o protegido')
            for i,pag in enumerate(pdf):
                txt=pag.get_text(sort=True)
                if len(re.sub(r'\W','',txt))<40:
                    avisos.append(f'p. {i+1}: poco texto, revisar imagen')
                    try:
                        import pytesseract
                        from PIL import Image
                        pix=pag.get_pixmap(dpi=170,colorspace=fitz.csGRAY)
                        txt+='\n[OCR por verificar]\n'+pytesseract.image_to_string(Image.frombytes('L',(pix.width,pix.height),pix.samples),lang='spa',timeout=40)
                    except Exception: avisos.append('OCR español no disponible o falló')
                yield f'p. {i+1}',txt
    elif ext in ('.docx','.xlsx'):
        with zipfile.ZipFile(p) as z:
            if sum(e.file_size for e in z.infolist())>100000000: raise ValueError('Documento demasiado grande')
        if ext=='.docx':
            d=docx.Document(p)
            yield 'párrafos','\n'.join(x.text for x in d.paragraphs)
            for i,t in enumerate(d.tables):
                yield f'tabla {i+1}','\n'.join(' | '.join(dict.fromkeys(c.text for c in row.cells)) for row in t.rows)
        else:
            d=openpyxl.load_workbook(p,read_only=True,data_only=False,keep_links=False)
            try:
                for h in d:
                    if (h.max_row or 0)>10000 or (h.max_column or 0)>200: raise ValueError('Hoja demasiado grande')
                    yield h.title,'\n'.join(str(i)+' | '+' | '.join('' if c is None else str(c) for c in r) for i,r in enumerate(h.values,1))
            finally: d.close()
    else: raise ValueError('Revisión manual del formato '+ext)

def analizar(p):
    a=[]; docs=[]; claves=[]
    try:
        for ref,txt in paginas_doc(p,a):
            docs.append('--- '+ref+' ---\n'+txt)
            cantidades=set(re.findall(r'\bCantidad\s*[:|]?\s*(\d+)\s*unidades?\b',txt,re.I))
            if len(cantidades)>1:a.append(ref+' contiene varias cantidades ('+', '.join(sorted(cantidades))+'). Verificar si son líneas distintas')
            for l in txt.splitlines():
                if re.search(r'plazo|garant[ií]a|cantidad|unidades|obligatori|adjuntar|inadmisi|excluyente|despacho|certificad|\butm\b|\biva\b|multa|\bkit\b|d[ií]as h[aá]bil|instalaci[oó]n|original|similar|equivalen|muestra',l,re.I):
                    claves.append(ref+' · '+l.strip()[:400])
        if not ''.join(docs).strip() or sum(len(x) for x in docs)<45: a.append('Texto insuficiente')
    except Exception as e: a.append(str(e)[:200])
    escribir(p.with_suffix(p.suffix+'.txt'),'\n\n'.join(docs))
    return dict(archivo=p.name,bytes=p.stat().st_size,sha256=hashlib.sha256(p.read_bytes()).hexdigest(),alertas=a,fragmentos=claves)

REGION='Región Metropolitana de Santiago'
TOTAL=re.compile(r'\b(?:Existen?|Hay|Se encontraron?)\s+([\d.]+)\s+resultados?\b',re.I)

def formulario(page,k):
    page.goto(url(k,1).split('?')[0],wait_until='domcontentloaded',timeout=30000)
    page.get_by_role('textbox').first.fill(k,timeout=15000)
    page.get_by_role('button',name=re.compile('^Buscar$',re.I)).first.click(timeout=10000)
    page.wait_for_url(lambda u: parse_qs(urlsplit(u).query).get('keywords')==[k],timeout=20000)
    page.get_by_role('region').get_by_role('combobox').nth(1).click(timeout=20000)
    page.get_by_role('option',name=REGION,exact=True).click(timeout=10000)
    page.wait_for_url(lambda u: parse_qs(urlsplit(u).query).get('region')==['13'],timeout=15000)

def leer_listado(page,k,p,red):
    inicio=time.monotonic()
    aviso=0
    previo=None
    motivo='Esperando respuesta del portal'
    while time.monotonic()-inicio<65:
        control()
        texto=page.locator('body').inner_text(timeout=5000)
        plano=' '.join(texto.split())
        if re.search('No ha sido posible obtener el listado|Access denied|verifica que eres humano|Bad Gateway|Gateway Time-out',plano,re.I):
            raise ValueError('El portal muestra un error o bloqueo. Ver diagnóstico')
        m=TOTAL.search(plano)
        n=int(m[1].replace('.','')) if m else None
        ids=COD.findall(texto)
        filtros=True
        if isinstance(page.url,str):
            q=parse_qs(urlsplit(page.url).query)
            filtros=all(q.get(clave)==[valor] for clave,valor in
                        [('region','13'),('keywords',k),('status','2'),('page_number',str(p))])
        filas=list(extraer(texto))
        if not filtros or REGION.casefold() not in plano.casefold():
            motivo='Faltan filtros de búsqueda, estado, página o región'
        elif not ids and (n==0 or (n is None and re.search('No se encontraron resultados',plano,re.I))):
            if previo==0:return texto,0,[]
            previo=0
            motivo='Confirmando listado vacío'
        elif n and filas and len(filas)==len(set(ids)) and len(filas)<=n:
            firma=(n,tuple(ids))
            if previo==firma:return texto,n,filas
            previo=firma
            motivo=f'Confirmando {len(filas)} fichas de {n}'
        else:
            previo=None
            motivo=f'Total anunciado {n if n is not None else "pendiente"}, códigos {len(ids)}, fichas legibles {len(filas)}'
        segundos=int(time.monotonic()-inicio)
        if segundos>=aviso:
            print(f'{segundos}s · {motivo}',*red[-1:],flush=True)
            aviso=segundos+10
        time.sleep(1)
    raise ValueError(motivo+' después de 65 s')

def diagnostico(page,carpeta,k,p,intento,exc,red):
    nombre=f'{k}_{p}_{intento+1}.png'
    try:page.screenshot(path=str(carpeta/nombre),timeout=4000)
    except Exception:nombre='sin captura'
    try:contenido=page.locator('body').inner_text(timeout=2500)
    except Exception:contenido='No hay texto disponible'
    with (carpeta/'diagnostico.txt').open('a',encoding='utf8') as f:
        print(ahora(),k,'página',p,'intento',intento+1,nombre,file=f)
        print(str(exc).splitlines()[0][:250],*red[-15:],contenido[:3000],sep='\n',file=f)

def buscar(page,carpeta,errores):
    red=[]
    def respuesta(r):
        if r.request.resource_type in ('document','xhr','fetch'):
            red.append(f'HTTP {r.status} {urlsplit(r.url).hostname}')
    def fallo(r):
        if r.resource_type in ('document','xhr','fetch','script'):
            red.append(f'{r.failure} {urlsplit(r.url).hostname}')
    page.on('response',respuesta)
    page.on('requestfailed',fallo)
    try:return recorrer(page,carpeta,errores,red)
    finally:
        page.remove_listener('response',respuesta)
        page.remove_listener('requestfailed',fallo)

def recorrer(page,carpeta,errores,red):
    datos={}
    for k in ['adquisicion','adquisición']:
        vistos=set(); p=1; paginas=1; total=None
        while p<=paginas:
            control()
            for intento in range(2):
                manual=intento and p==1
                red.clear()
                print(k,'página',p,'de',paginas if total is not None else '?','· formulario' if manual else '· enlace directo',flush=True)
                try:
                    if manual:formulario(page,k)
                    else:page.goto(url(k,p),wait_until='domcontentloaded',timeout=30000)
                    texto,n,filas=leer_listado(page,k,p,red)
                    (carpeta/f'{k}_{p}_{intento}.txt').write_text(texto,encoding='utf8')
                    if total is None:
                        total=n
                        if n==0:
                            paso(carpeta,'pagina',consulta=k,pagina=p,total=0,codigos=[])
                            print(k,'sin resultados en el portal',flush=True)
                            break
                        paginas=math.ceil(total/len(filas))
                    if total>10000:raise ValueError("Portal limita a 10.000 procesos")
                    if n!=total:raise ValueError("Cambió el total durante la búsqueda")
                    if all(r[0] in vistos for r in filas): raise ValueError('Página repetida')
                    for r in filas:
                        vistos.add(r[0]); datos[r[0]]=r
                    paso(carpeta,'pagina',consulta=k,pagina=p,url=url(k,p),total=total,codigos=[r[0] for r in filas])
                    print('Únicos en esta consulta',len(vistos),'de',total)
                    break
                except InterruptedError:raise
                except Exception as e:
                    diagnostico(page,carpeta,k,p,intento,e,red)
                    print(str(e)[:140],'· Ver Diagnóstico',flush=True)
                    if intento: errores.append(f'{k} página {p} sin verificar: {str(e)[:100]}')
                    else: time.sleep(2)
            p+=1
            if total and total>10000: break
        if total is not None and len(vistos)!=total: errores.append(f'{k} recuperados {len(vistos)} de {total}')
    return datos

def ficha(page,c,folder):
    folder.mkdir(parents=True,exist_ok=True)
    files=[]; alerts=[]
    page.goto(FICHA+c,wait_until='domcontentloaded',timeout=60000)
    label=page.get_by_text('Adjuntos',exact=True).first
    label.wait_for(timeout=105000)
    zona=label.locator('xpath=../..')
    links=zona.locator('a')
    try: links.first.wait_for(timeout=15000)
    except Exception: alerts.append('Adjuntos sin confirmar')
    texto=page.locator('body').inner_text()
    escribir(folder/'ficha.txt',texto)
    if c not in texto: raise ValueError('Código de ficha no coincide')
    for campo,sig in [('Nombre','Descripción'),('Descripción','Dirección de entrega'),('Dirección de entrega','Plazo de entrega'),('Plazo de entrega','Presupuesto estimado'),('Presupuesto estimado','Fecha de publicación')]:
        m=re.search(r'(?m)^'+campo+r'\s*\n(.*?)\n'+sig, texto,re.S)
        if not m or not m[1].strip() or m[1].strip() in ('undefined','null','-'): alerts.append('Sin confirmar: '+campo)
    if not re.search(r'recibiendo cotizaciones',texto,re.I):alerts.append('Reconfirmar vigencia en el listado antes de cotizar')
    if re.search(r'(?im)^\s*(cerrada|cancelada|desierta)\s*$',texto): alerts.append('Posible cierre o cancelación')
    if not links.count(): alerts.append('Ningún archivo descargado')
    if page.locator('a').filter(has_text=re.compile(r'\.(pdf|docx?|xlsx?|zip|rar|png|jpg)\s*$',re.I)).count()>links.count():
        alerts.append('Hay enlaces de archivo fuera de la sección. Revisar ficha manualmente')
    for i in range(links.count()):
        control()
        link=links.nth(i)
        nombre=link.inner_text().strip()
        for n in range(2):
            try:
                with page.expect_download(timeout=55000) as ev:
                    link.click(timeout=10000)
                d=ev.value
                ext=Path(d.suggested_filename).suffix.lower()
                if ext not in ('.pdf','.docx','.xlsx','.doc','.xls','.zip','.rar','.png','.jpg','.jpeg'):
                    ext=Path(nombre).suffix.lower()
                if ext not in ('.pdf','.docx','.xlsx','.doc','.xls','.zip','.rar','.png','.jpg','.jpeg'):ext='.bin'
                p=folder/f'anexo_{i+1:02}{ext}'
                d.save_as(p)
                if not p.stat().st_size:raise ValueError('Archivo vacío')
                r=analizar(p); r['original']=nombre
                files.append(r)
                paso(folder.parent,'anexo',codigo=c,nombre=nombre,archivo=p.name,sha256=r['sha256'],bytes=r['bytes'],alertas=r['alertas'])
                break
            except Exception as e:
                if n:alerts.append('Error de descarga '+nombre+': '+str(e)[:100])
                else:time.sleep(3)
    if len(files)!=links.count(): alerts.append('Inventario de anexos incompleto')
    return dict(archivos=files,alertas=alerts,detectados=links.count())

def salida(folder,filas,informe,errores):
    esc=html.escape
    escribir(folder/'control.json',json.dumps(dict(errores=errores,compras=informe),ensure_ascii=False,indent=2))
    htmls=['''<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Adquisiciones RM · revisión</title>
<style>body{background:#f1f5f7;color:#152e43;font:16px/1.45 system-ui;margin:4% auto;max-width:980px;padding:0 12px}article{background:white;padding:18px;border-left:5px solid #007675;border-radius:6px;margin:12px 0}h2{font-size:18px;margin:4px 0}a{color:#005d94}b{color:#963613}summary{cursor:pointer}small{font-size:14px}</style>
<h1>Revisión de anexos · RM</h1>''']
    htmls.append('<p>Registros de esta ejecución. Cada subtotal necesita validación de unidades, presentación, compatibilidad, impuesto y despacho. Ninguna compra se envía automáticamente.</p>')
    listas=[x for v in informe.values() for x in v.get('lineas',[])]
    htmls.append(f'<p>{len(informe)} fichas intentadas · {len(listas)} líneas detectadas · {sum(bool(x.get("ofertas")) for x in listas)} con páginas de proveedores leídas</p>')
    htmls.append(f'{ahora():%d/%m/%Y %H:%M} Santiago · {len(filas)} seleccionadas · {sum(len(x.get("archivos",[])) for x in informe.values())} archivos guardados. Sin validación comercial automática.')
    for e in errores:htmls.append('<p><b>'+esc(e)+'</b></p>')
    for c,n,o,d,b in filas:
        v=informe.get(c,{}); docs=v.get('archivos',[])
        estado='VENCIDA' if d<=ahora() else ('PENDIENTE' if not v else ('INCOMPLETA' if v.get('alertas') or not docs or any(a['alertas'] for a in docs) else 'LECTURA PENDIENTE DE REVISIÓN'))
        importe='sin informar' if b is None else '$ '+format(b,',').replace(',','.')
        htmls.append(f'<article><small><a href="{FICHA+c}">{c}</a> · {d:%d/%m/%Y %H:%M} · {esc(o)}</small><h2>{esc(n)}</h2>Presupuesto {importe} · <b>{estado}</b> · {len(docs)} archivos')
        if (folder/c/'ficha.txt').exists():htmls.append(f' · <a href="{c}/ficha.txt">Ficha capturada</a>')
        for a in v.get('alertas',[]):htmls.append('<br><b>'+esc(a)+'</b>')
        for a in docs:
            link=c+'/'+a['archivo']
            htmls.append(f'<p><a href="{link}">{esc(a["original"])}</a> · <a href="{link}.txt">Texto completo</a></p>')
            for msg in a['alertas']:htmls.append('<b>'+esc(msg)+'</b><br>')
            htmls.append('<details><summary>Fragmentos para revisar</summary>'+'<br>'.join(esc(x) for x in a['fragmentos'])+'</details>')
        htmls.append(vista(v,b))
        htmls.append('</article>')
    escribir(folder/'revision.html','\n'.join(htmls))

def ejecutar():
    import argparse
    ap=argparse.ArgumentParser()
    ap.add_argument('--max',type=int,default=0,help='0 para todas las seleccionadas')
    ap.add_argument('--codigos',nargs='+',help='Solo si aparecen vigentes en el listado de hoy')
    ap.add_argument('--visible',action='store_true')
    ap.add_argument('--todo-presupuesto',action='store_true')
    ap.add_argument('--solo-anexos',action='store_true')
    ap.add_argument('--solo-titulo',action='store_true')
    args=ap.parse_args()
    global TODOS
    TODOS=args.todo_presupuesto
    folder=BASE/'resultados'/ahora().strftime('%Y%m%d_%H%M%S_%f')
    folder.mkdir(parents=True)
    if os.environ.get('RADAR_PANEL_DIR'):
        escribir(Path(os.environ['RADAR_PANEL_DIR'])/'directorio.txt',folder.name)
    print(folder,flush=True)
    errores=[]; informe={}; filas=[]
    estado='interrumpida'
    salida(folder,filas,informe,['En curso'])
    try:
        with sync_playwright() as pw:
            try: b=pw.chromium.launch(channel='chrome',headless=not args.visible)
            except Exception:b=pw.chromium.launch(headless=not args.visible)
            ctx=b.new_context(accept_downloads=True,locale='es-CL',timezone_id='America/Santiago')
            page=ctx.new_page()
            paso(folder,'inicio',limite=args.max,region=13)
            datos=buscar(page,folder,errores)
            paso(folder,'listado',unicos=len(datos),errores=list(errores))
            guardar(folder/'listado.csv',datos.values())
            filas=[r for r in datos.values() if COD.fullmatch(r[0]) and (not args.solo_titulo or FILTRO.search(r[1])) and en_rango(r[4]) and r[3]>ahora()]
            filas.sort(key=lambda r:(bool(RIESGO.search(r[1])),r[3],r[0]))
            guardar(folder/'activas_al_inicio.csv',filas)
            if args.codigos:
                filas=[r for r in filas if r[0] in args.codigos]
                for c in set(args.codigos)-{r[0] for r in filas}:errores.append(c+' fuera de la selección actual')
            if args.max>0:filas=filas[:args.max]
            escribir(folder/'seleccion.txt','\n'.join(r[0] for r in filas))
            if not filas:errores.append('Sin resultados verificables. Revisar estado del portal.')
            salida(folder,filas,informe,errores)
            for i,(c,n,o,d,monto) in enumerate(filas,1):
                control()
                print(f'{i}/{len(filas)} {c} {n[:70]}',flush=True)
                if d<=ahora():informe[c]={'alertas':['Vencida al iniciar ficha']}
                else:
                    p=ctx.new_page()
                    try: informe[c]=ficha(p,c,folder/c)
                    except InterruptedError:raise
                    except Exception as ex:
                        informe[c]={'alertas':[str(ex)[:250]]}
                        try:p.screenshot(path=str(folder/c/'error.png'))
                        except Exception:pass
                    finally:p.close()
                    item=informe[c]
                    if not monto:item.setdefault('alertas',[]).append('Monto sin informar' if monto is None else 'Presupuesto de $0, verificar antes de ofertar')
                    if not FILTRO.search(n):item.setdefault('alertas',[]).append('Coincidencia del buscador fuera del título. Revisar adquisición')
                    if RIESGO.search(n):item.setdefault('alertas',[]).append('Revisar si incluye servicios o mano de obra')
                    if item.get('archivos'):
                        try:
                            item['lineas'],notas=extraer_lineas(folder/c,n,item.get('archivos',[]))
                            item.setdefault('alertas',[]).extend(notas)
                        except Exception as exc:item.setdefault('alertas',[]).append('No se pudieron extraer productos '+str(exc)[:160])
                paso(folder,'ficha',codigo=c,descargados=len(informe[c].get('archivos',[])),alertas=informe[c].get('alertas',[]),lineas=[{'producto':x['producto'],'cantidad':x['cantidad'],'fuente':x['origen']} for x in informe[c].get('lineas',[])])
                salida(folder,filas,informe,errores)
            if not args.solo_anexos:
                # Contexto separado para no compartir sesiones de Mercado Público.
                tiendas=b.new_context(accept_downloads=False,locale='es-CL',timezone_id='America/Santiago')
                motor=Motor(tiendas,folder)
                for c,n,o,d,monto in filas:
                    item=informe.get(c,{})
                    if any('Posible cierre' in a for a in item.get('alertas',[])):continue
                    if RIESGO.search(n):
                        paso(folder,'revisar_servicio',codigo=c)
                        continue
                    for linea in item.get('lineas',[]):
                        control()
                        print('Proveedores',c,linea['producto'][:70],flush=True)
                        try:motor.cotizar(linea,d)
                        except Exception as e:linea.setdefault('errores',[]).append(str(e)[:160])
                        paso(folder,'proveedores',codigo=c,consulta=linea.get('consulta'),origen=linea['origen'],paginas=[r['url'] for r in linea.get('ofertas',[])],errores=linea.get('errores',[]))
                        if motor.bloqueo and motor.bloqueo not in errores:errores.append(motor.bloqueo)
                        salida(folder,filas,informe,errores)
                tiendas.close()
            b.close()
            estado='parcial' if errores or any(v.get('alertas') or any(a['alertas'] for a in v.get('archivos',[])) or any(x.get('errores') or not x.get('cantidad') for x in v.get('lineas',[])) for v in informe.values()) else 'recorrido terminado, revisar evidencia'
    except Exception as e:
        errores.append(str(e)[:250]);traceback.print_exc()
    finally:
        salida(folder,filas,informe,errores)
        paso(folder,'fin',estado=estado)
        print(resumen(folder,filas,informe,errores,estado))
        print('Revisión:',folder/'revision.html')
        if os.name=='nt' and not os.environ.get('RADAR_PANEL_DIR'):os.startfile(str(folder/'revision.html'))
    return 1 if estado in ("parcial","interrumpida") or errores or any(v.get('alertas') or any(x.get('errores') or not x.get('ofertas') for x in v.get('lineas',[])) or any(a['alertas'] for a in v.get('archivos',[])) for v in informe.values()) else 0
if __name__=='__main__':sys.exit(ejecutar())
