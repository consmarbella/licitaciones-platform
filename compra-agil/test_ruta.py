"""Pruebas reproducibles sin internet, datos de usuarios ni anexos reales."""
import json
import unittest
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, patch

import pymupdf as fitz
from radar import ficha, ahora, buscar, salida
from proveedores import Motor, evaluar
from lineas import extraer_lineas, consulta, tabla
from ruta import resumen


def pdf(cantidad):
    with fitz.open() as doc:
        doc.new_page().insert_text((35, 45),
            f'ADQUISICION DE {cantidad} KITS DE TECLADO Y MOUSE\n'
            'Teclado USB de 104 teclas y mouse de oficina')
        return doc.tobytes()


def obtener(carpeta, codigo, contenido):
    page = MagicMock()
    page.locator.return_value.inner_text.return_value = (
        f'Detalle Compra Ágil {codigo}\nNombre\nTeclados\nDescripción\n'
        'Compra de teclados\nDirección de entrega\nSantiago\nPlazo de entrega\n'
        'Cinco días\nPresupuesto estimado\n2000000\nFecha de publicación\n'
        'Recibiendo cotizaciones')
    links = page.get_by_text.return_value.first.locator.return_value.locator.return_value
    links.count.return_value = 1
    page.locator.return_value.filter.return_value.count.return_value = 1
    links.nth.return_value.inner_text.return_value = 'bases.pdf'
    download = page.expect_download.return_value.__enter__.return_value.value
    download.suggested_filename = 'bases.pdf'
    download.save_as.side_effect = lambda p: p.write_bytes(contenido)
    item = ficha(page, codigo, carpeta / codigo)
    download.save_as.assert_called_once()
    item['lineas'], _ = extraer_lineas(carpeta / codigo, 'Teclados', item['archivos'])
    return item


class Ruta(unittest.TestCase):
    def test_mismo_codigo_mismo_nombre_cambia_cantidad(self):
        with TemporaryDirectory() as tmp:
            a, b = [obtener(Path(tmp)/dia, '1-2-COT26', pdf(n))
                    for dia,n in [('lunes',4),('martes',100)]]
            self.assertNotEqual(a['archivos'][0]['sha256'], b['archivos'][0]['sha256'])
            self.assertEqual([a['lineas'][0]['cantidad'], b['lineas'][0]['cantidad']], [4,100])

    def test_setenta_compras(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            informe = {}
            filas = []
            fecha = ahora()+timedelta(days=1)
            motor = Motor(MagicMock(), folder)
            def busqueda(q):
                return ['https://ejemplo.cl/teclado']
            def tienda(url, q):
                return dict(url=url, stock=20, precio=10000, iva='incluido', alertas=[],
                            titulo='Kit teclado y mouse', ref='ejemplo.txt')
            with patch.object(motor,'buscar',side_effect=busqueda),patch.object(motor,'visitar',side_effect=tienda):
                for i in range(1,71):
                    c = f'100-{i}-COT26'
                    filas.append((c,'Adquisición de teclados','Entidad',fecha,1000000))
                    item = informe[c] = obtener(folder,c,pdf(i))
                    self.assertEqual(item['lineas'][0]['cantidad'],i)
                    motor.cotizar(item['lineas'][0],fecha)
            salida(folder,filas,informe,[])
            s = resumen(folder,filas,informe,[],'simulación')
            self.assertEqual(s['anexos_descargados'],70)
            self.assertEqual(s['lineas_con_subtotal_preliminar'],20)
            self.assertEqual(s['consultas_distintas'],1)
            self.assertEqual(len(list(folder.glob('*/anexo_01.pdf'))),70)

    def test_listado_partido(self):
        from radar import leer_listado,url
        p=MagicMock()
        p.url=url("adquisicion",1)
        p.locator.return_value.inner_text.return_value=(
            "Existen 17 resultados para tu búsqueda adquisicion\nRegión Metropolitana de Santiago\n"
            "Publicada\nrecibiendo cotizaciones\n4776-505-COT26\n"
            "SERVICIO DE ARRIENDO, INSTALACION, CONFIGURACION, PUESTA EN MARCHA Y ADQUISICION DE SWITCH DE ACCESO DE ALTA CAPACIDAD PARA ISL CENTRO DE SALUD CAPREDENA SANTIAGO\n"
            "Publicada el\n29/12/2026\n16:03\nFinaliza el\n31/12/2026\n13:30\n"
            "Presupuesto estimado\n$ 6.900.000\nCAJA DE PREVISION DE LA DEFENSA NACIONAL\nRecibiendo cotizaciones")
        with patch("radar.time.sleep"):
            _,n,filas=leer_listado(p,"adquisicion",1,[])
        self.assertEqual((n,filas[0][0],filas[0][4]),(17,'4776-505-COT26',6900000))
        self.assertEqual(filas[0][3].strftime("%d/%m/%Y %H:%M"),"31/12/2026 13:30")

    def test_vacio_y_error(self):
        from radar import leer_listado,url
        p=MagicMock()
        p.url=url("adquisicion",1)
        body=p.locator.return_value.inner_text
        body.return_value="Región Metropolitana de Santiago\nExisten 0 resultados"
        with patch("radar.time.sleep"):
            self.assertEqual(leer_listado(p,"adquisicion",1,[])[1:],(0,[]))
        body.return_value+="\nNo ha sido posible obtener el listado"
        with self.assertRaises(ValueError):leer_listado(p,"adquisicion",1,[])

    def test_cantidades_ambiguas(self):
        filas = [['Características','Hervidor industrial'],
                 ['Cantidad','7 unidades'],['Cantidad','4 unidades']]
        self.assertIsNone(next(tabla(filas,'tabla'))['cantidad'])

    def test_paginas_repetidas(self):
        p = MagicMock()
        p.locator.return_value.inner_text.return_value = (
            'Existen 2 resultados\nRegión Metropolitana de Santiago\n'
            'Publicada recibiendo cotizaciones\n1-1-COT26\nAdquisición de kits\n'
            'Publicada el\n01/01/2026\n12:00\nFinaliza el\n02/01/2026\n12:00\n'
            'Presupuesto estimado\n$ 2.000.000\nEntidad\n')
        with TemporaryDirectory() as tmp, patch('radar.time.sleep'):
            errores = []
            self.assertEqual(len(buscar(p,Path(tmp),errores)),1)
            self.assertTrue(any('repetida' in e for e in errores))

    def test_accesorio_y_medida(self):
        r = evaluar('parlante 15 pulgadas','Funda parlante 115 pulgadas','Agotado',[])
        self.assertEqual(r['stock'],0)
        self.assertIn('Posible accesorio',r['alertas'])
        self.assertIn('Falta acreditar 15 pulgadas',r['alertas'])

    def test_stock_por_pedido(self):
        with TemporaryDirectory() as tmp:
            ctx = MagicMock()
            page = ctx.new_page.return_value
            page.url = 'https://ejemplo.cl/ficha'
            page.goto.return_value.status = 200
            def locator(k):
                elem = MagicMock()
                elem.first.inner_text.return_value = 'Kit teclado'
                elem.inner_text.return_value = 'Kit teclado\n$10.000\nEn stock 4 Artículos\nIVA incluido'
                elem.evaluate_all.return_value = [page.url]
                elem.all_text_contents.return_value = [json.dumps({'@type':'Product','name':'Kit teclado',
                    'offers':{'priceCurrency':'CLP','price':'10000'}})]
                return elem
            page.locator.side_effect = locator
            motor = Motor(ctx, Path(tmp))
            for n in [4,5]:
                x = dict(producto='Kit teclado',requisito='',cantidad=n)
                motor.cotizar(x,ahora()+timedelta(hours=1))
                self.assertEqual('subtotal_condicional' in x['ofertas'][0], n==4)
            self.assertEqual(page.goto.call_count,2)
            motor.cotizar(x,ahora()-timedelta(hours=1))
            self.assertFalse(x['ofertas'])
            page.goto.return_value.status=429
            with self.assertRaises(RuntimeError):
                motor.buscar('otra consulta')
            self.assertTrue(motor.bloqueo)


if __name__ == '__main__':
    unittest.main()
