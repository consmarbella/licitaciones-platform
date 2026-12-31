"""Prueba local de captura de fichas y anexos. No certifica cumplimiento comercial."""
import hashlib, json, os, subprocess, sys, tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent

def exigir(ok, motivo):
    if not ok:
        raise ValueError(motivo)

def comprobar(d):
    def leer(nombre):
        return (d / nombre).read_text(encoding='utf8')
    resumen = json.loads(leer('resumen.json'))
    exigir(not resumen["errores"], str(resumen["errores"]))
    compras = json.loads(leer('control.json'))['compras']
    seleccion = leer('seleccion.txt').splitlines()
    exigir(seleccion and set(seleccion)==set(compras), 'Selección vacía o fichas faltantes')
    eventos = [json.loads(x) for x in leer('ruta.jsonl').splitlines()]
    for palabra in ('adquisicion','adquisición'):
        paginas = [e for e in eventos if e['etapa']=='pagina' and e['consulta']==palabra]
        ids = {c for p in paginas for c in p['codigos']}
        exigir(paginas and all(p['total']==len(ids) for p in paginas), 'Listado incompleto '+palabra)
    for c,item in compras.items():
        adj = item.get('archivos',[])
        print(c, len(adj), 'anexos', item.get('alertas',[]))
        exigir(c in leer(c+'/ficha.txt'), 'Falta ficha '+c)
        exigir(adj and len(adj)==item.get('detectados'), 'Faltan adjuntos verificables '+c)
        for a in adj:
            ruta = d/c/a['archivo']
            exigir(ruta.stat().st_size>0 and hashlib.sha256(ruta.read_bytes()).hexdigest()==a['sha256'], 'Archivo distinto '+str(ruta))
            exigir(leer(c+'/'+ruta.name+'.txt').strip() and not a['alertas'], 'Revisar extracción '+str(ruta))
    print('Archivos y listado comprobados. Revisar contenido técnico y alertas por separado.')

def main():
    with tempfile.TemporaryDirectory() as tmp:
        marker = Path(tmp)/'directorio.txt'
        cmd = [sys.executable,'-X','utf8','-u','radar.py','--visible','--solo-anexos','--max','3','--todo-presupuesto']
        proc = subprocess.run(cmd,cwd=BASE,env=dict(os.environ,RADAR_PANEL_DIR=tmp))
        exigir(marker.exists(),'El proceso no inició una corrida. Revisa el error de Python.')
        d = BASE/'resultados'/marker.read_text(encoding='utf8').strip()
        print('Evidencia de esta ejecución',d)
        comprobar(d)
        return proc.returncode

if __name__=='__main__':
    try:
        sys.exit(main())
    except (ValueError,KeyError,OSError) as exc:
        sys.exit('Prueba pendiente o fallida — '+str(exc))
