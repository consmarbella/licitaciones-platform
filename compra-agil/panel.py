"""Panel privado en loopback. La interfaz solo requiere la biblioteca estándar."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json, os, re, subprocess, sys, threading, time, webbrowser, secrets
from urllib.parse import urlsplit, unquote

BASE=Path(__file__).resolve().parent
OUT=BASE/'resultados'
STATE=OUT/'panel'
KEY=secrets.token_hex(24)
lock=threading.RLock()
process=None
settings={}
next_run=0
notice='Listo para buscar'
session=False

def preparacion():
    import venv
    env=BASE/'.venv'
    py=env/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
    if not py.is_file():
        print('Creando entorno local de Python…',flush=True)
        venv.create(env,with_pip=True)
    if subprocess.call([str(py),'-c','import playwright,pymupdf,docx,openpyxl,tzdata'],stderr=subprocess.DEVNULL):
        subprocess.check_call([str(py),'-m','pip','install','-r','requirements.txt'])
    chrome=any((Path(os.getenv(k,''))/'Google/Chrome/Application/chrome.exe').exists()
               for k in ['ProgramFiles','ProgramFiles(x86)','LOCALAPPDATA'])
    if not chrome and not (env/'navegador.ok').exists():
        subprocess.check_call([str(py),'-m','playwright','install','chromium'])
        (env/'navegador.ok').touch()
    if (STATE/'detener').exists():return 1
    return subprocess.call([str(py),'-X','utf8','-u','radar.py',*sys.argv[2:]])

def iniciar(cfg):
    global process,notice,settings,session,next_run
    if process is not None:raise ValueError('Ya hay una búsqueda en ejecución')
    settings=cfg.copy()
    args=[sys.executable,'-X','utf8','-u','panel.py','worker']
    for flag in ('visible','solo-anexos','todo-presupuesto','solo-titulo'):
        if cfg.get(flag):args.append('--'+flag)
    if cfg.get('tres'):args.extend(['--max','3'])
    for name in ['pausa','detener','directorio.txt']:(STATE/name).unlink(missing_ok=True)
    with (STATE/'actividad.log').open('wb') as f:
        process=subprocess.Popen(args,cwd=BASE,env=dict(os.environ,RADAR_PANEL_DIR=str(STATE),PYTHONUTF8='1'),stdout=f,stderr=subprocess.STDOUT)
    session=True
    notice='Preparando búsqueda'
    next_run=time.time()+7200 if cfg.get('auto') else 0

def vigilar():
    global process,notice,next_run
    with lock:
        if process is not None and process.poll() is not None:
            notice=('Detenida' if (STATE/'detener').exists() else
                    'Terminada con pendientes o errores' if process.returncode else 'Recorrido terminado · revisa la evidencia')
            process=None
        if process is None and next_run and time.time()>=next_run:iniciar(settings)

def leer(p):
    try:return p.read_text(encoding='utf8',errors='replace')
    except OSError:return ''

def carpetas():
    return sorted([p.name for p in OUT.iterdir() if p.is_dir() and re.fullmatch(r'\d{8}_\d{6}_\d{6}',p.name)],reverse=True)

def estado():
    vigilar()
    with lock:
        dirs=carpetas()
        actual=leer(STATE/'directorio.txt').strip() if session else ''
        carpeta=OUT/actual if actual in dirs else None
        metricas=[0,0,0,0]
        errores=[]
        if carpeta:
            try:
                datos=json.loads(leer(carpeta/'control.json'))
                fichas=datos.get('compras',{})
                errores=datos.get('errores',[])[:6]
                metricas=[len(leer(carpeta/'seleccion.txt').splitlines()),len(fichas),
                    sum(len(v.get('archivos',[])) for v in fichas.values()),
                    len({r['url'] for v in fichas.values() for l in v.get('lineas',[]) for r in l.get('ofertas',[])})]
            except (ValueError,KeyError):pass
        pausa=(STATE/'pausa').exists()
        texto=notice
        if process is not None:
            texto='Deteniendo…' if (STATE/'detener').exists() else 'Pausa solicitada' if pausa else 'En búsqueda' if carpeta else notice
        return dict(estado=texto,activo=process is not None,pausa=pausa,actual=actual,metricas=metricas,
            errores=errores,log=leer(STATE/'actividad.log')[-1600:] if session else '',
            historial=dirs,diagnosticos=[d for d in dirs if (OUT/d/"diagnostico.txt").is_file()],programada=bool(next_run))

class Panel(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def local(self):return self.headers.get('Host') in ('127.0.0.1:8501','localhost:8501')
    def enviar(self,data,tipo='application/json',adjunto=False):
        self.send_response(200)
        self.send_header('Content-Type',tipo)
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Length',str(len(data)))
        if adjunto:self.send_header('Content-Disposition','attachment')
        self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        if not self.local():return self.send_error(403)
        ruta=unquote(urlsplit(self.path).path)
        if ruta=='/':return self.enviar(leer(BASE/'panel.html').replace('@@KEY@@',KEY).encode(),'text/html; charset=utf-8')
        if ruta=='/estado':return self.enviar(json.dumps(estado()).encode())
        if ruta.startswith('/resultados/'):
            p=(BASE/ruta[1:]).resolve()
            if p.is_relative_to(OUT.resolve()) and p.is_file() and p.relative_to(OUT.resolve()).parts[0] in carpetas():
                if p.name=='revision.html':return self.enviar(p.read_bytes(),'text/html; charset=utf-8')
                if p.suffix in ('.txt','.json','.jsonl','.log'):return self.enviar(p.read_bytes(),'text/plain; charset=utf-8')
                return self.enviar(p.read_bytes(),'application/octet-stream',True)
        self.send_error(404)
    def do_POST(self):
        global next_run
        if not self.local() or self.headers.get('X-Panel')!=KEY:return self.send_error(403)
        try:
            with lock:
                vigilar()
                if self.path=='/buscar':
                    cfg=json.loads(self.rfile.read(min(2000,int(self.headers.get('Content-Length','0')))))
                    if not isinstance(cfg,dict):raise ValueError()
                    iniciar(cfg)
                elif self.path=='/detener':
                    next_run=0
                    (STATE/'detener').touch()
                    (STATE/'pausa').unlink(missing_ok=True)
                elif self.path=='/pausa' and process:
                    p=STATE/'pausa'
                    if p.exists():p.unlink()
                    else:p.touch()
                else:raise ValueError()
                self.enviar(b'{}')
        except (ValueError,OSError):self.send_error(409)

if __name__=='__main__':
    if sys.argv[1:2]==['worker']:raise SystemExit(preparacion())
    STATE.mkdir(parents=True,exist_ok=True)
    servidor=ThreadingHTTPServer(('127.0.0.1',8501),Panel)
    servidor.timeout=1
    url='http://127.0.0.1:8501'
    print('Panel disponible en',url,'· Mantén esta ventana abierta.')
    webbrowser.open(url)
    try:
        while True:
            servidor.handle_request()
            vigilar()
    except KeyboardInterrupt:
        (STATE/'detener').touch()
    finally:servidor.server_close()
