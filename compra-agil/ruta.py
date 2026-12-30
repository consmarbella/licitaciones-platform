"""Registro verificable y local. Jamás se carga como entrada de una ejecución."""
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
import json

def paso(folder,etapa,**campos):
    instante=datetime.now(ZoneInfo("America/Santiago")).isoformat()
    with (folder/"ruta.jsonl").open("a",encoding="utf-8") as out:
        print(json.dumps(dict(hora=instante,etapa=etapa,**campos),ensure_ascii=False),file=out)

def resumen(folder,filas,informe,errores,estado):
    anexos=[a for v in informe.values() for a in v.get("archivos",[])]
    lineas=[x for v in informe.values() for x in v.get("lineas",[])]
    ofertas=[r for x in lineas for r in x.get("ofertas",[])]
    datos=dict(estado=estado,seleccionadas=len(filas),fichas_intentadas=len(informe),
               con_descarga=len([v for v in informe.values() if v.get('archivos')]),
               anexos_descargados=len(anexos),anexos_con_alertas=sum(bool(a['alertas']) for a in anexos),
               lineas=len(lineas),sin_cantidad=sum(not x['cantidad'] for x in lineas),
               consultas_distintas=len({x['consulta'] for x in lineas if x.get('consulta')}),
               paginas_proveedor_leidas=len({r['url'] for r in ofertas}),
               fichas_con_alertas=sum(bool(x.get('alertas')) for x in informe.values()),
               lineas_con_subtotal_preliminar=sum(any(r.get('subtotal_condicional') for r in x.get('ofertas',[])) for x in lineas),
               errores=errores)
    (folder/'resumen.json').write_text(json.dumps(datos,ensure_ascii=False,indent=2),encoding='utf-8')
    return datos
