"""Prueba local de navegación y descarga. No requiere Mercado Público ni servicios de IA."""
from radar import *
from tempfile import TemporaryDirectory
def prueba():
    with TemporaryDirectory() as tmp,sync_playwright() as pw:
        dst=Path(tmp)
        b=pw.chromium.launch()
        p=b.new_page()
        with fitz.open() as doc:
            doc.new_page().insert_text((30,40),'Cantidad 7 unidades\nCantidad 4 unidades\nFicha de prueba local de hervidores para compra.')
            pdf=doc.tobytes()
        def simular(route):
            u=route.request.url
            if u.endswith('/pdf'):return route.fulfill(body=pdf,content_type='application/pdf',headers={'Content-Disposition':'attachment; filename=archivo.pdf'})
            if '/ficha?' in u:return route.fulfill(content_type='text/html; charset=utf-8',body="""<h1>Detalle 123-45-COT26</h1><p>Nombre</p><p></p><p>Descripción</p><div><div><p>Adjuntos</p></div><div><a onclick="window.location='/pdf'">TDR.pdf</a></div></div>""")
            return route.fulfill(content_type='text/html; charset=utf-8',body="""<pre>Existen 2 resultados para tu búsqueda
Región Metropolitana de Santiago
Publicada recibiendo cotizaciones
123-45-COT26
Adquisición de hervidores
Publicada el
30/12/2026
13:00
Finaliza el
04/01/2027
13:00
Presupuesto estimado
$ 2.000.000
Organismo
</pre>""")
        p.route('**/*',simular)
        errores=[]
        from unittest.mock import patch
        with patch('radar.time.sleep'):
            data=buscar(p,dst,errores)
        assert len(data)==1 and len(errores)==4,errores
        rec=ficha(p,'123-45-COT26',dst/'123-45-COT26')
        assert len(rec['archivos'])==1 and rec['alertas'] and '4, 7' in rec['archivos'][0]['alertas'][0]
        bad=dst/'falso.pdf';bad.write_text('<html>error</html>')
        assert analizar(bad)['alertas']
        salida(dst,list(data.values()),{'123-45-COT26':rec},errores)
        assert 'Página repetida' in (dst/'revision.html').read_text(encoding='utf8')
        print('OK: deduplicación, cobertura parcial, clic sin URL, alerta de cantidad, ficha vacía y falso PDF')
        b.close()
if __name__=='__main__':prueba()
