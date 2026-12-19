"""Árbol de partes de la moto (datos iniciales).

Cada zona (padre) se dibuja en el SVG de la orden de trabajo; sus hijos son las partes concretas.
  (codigo, nombre, palabras que dice el cliente, palabras para buscar repuestos en el inventario)
"""

ZONAS = [
    # (codigo_zona, nombre, palabras_zona, [hijos])
    ('motor', 'Motor', 'motor, ruido de motor, se apaga, humo, pierde fuerza, no acelera', [
        ('aceite_motor', 'Aceite y filtro de aceite', 'aceite, cambio de aceite, lubricante, filtro de aceite', 'aceite, filtro aceite'),
        ('bujia', 'Bujía y encendido', 'bujia, no prende, no enciende, falla al encender, fallas', 'bujia'),
        ('filtro_aire', 'Filtro de aire', 'filtro de aire, filtro aire, aire', 'filtro aire'),
        ('carburacion', 'Carburador / inyección', 'carburador, inyeccion, inyector, acelerador, ahoga, calibracion, cuerpo de aceleracion', 'carburador, inyector, kit carburador'),
        ('embrague', 'Embrague', 'embrague, clutch, patina, disco de embrague, croche', 'embrague, clutch, disco embrague'),
        ('distribucion', 'Distribución y válvulas', 'distribucion, valvulas, cadenilla, tensor, regulacion de valvulas, ruido arriba', 'cadenilla, tensor, valvula'),
        ('empaques', 'Empaques y fugas', 'empaque, fuga, retenes, bota aceite, sello', 'empaque, reten, kit empaques'),
        ('refrigeracion', 'Refrigeración', 'radiador, refrigerante, calienta, sobrecalienta, ventilador', 'refrigerante, radiador'),
    ]),
    ('electrico', 'Sistema eléctrico', 'electrico, electrica, sistema electrico, corto, no hay corriente', [
        ('bateria', 'Batería', 'bateria, se descarga, no carga, sin corriente', 'bateria'),
        ('arranque', 'Motor de arranque', 'arranque, burro de arranque, starter, no gira, selenoide, solenoide', 'arranque, burro, solenoide'),
        ('carga', 'Carga (regulador y estator)', 'regulador, estator, rectificador, carga de bateria, bobina de carga, magneto', 'regulador, estator, rectificador'),
        ('bobina_cdi', 'Bobina y CDI', 'bobina, cdi, chispa, sin chispa, modulo de encendido', 'bobina, cdi'),
        ('luces', 'Luces', 'luces, faro, foco, stop, direccionales, farola, bombillo, luz', 'foco, faro, stop, direccional, bombillo'),
        ('cableado', 'Cableado y fusibles', 'cableado, cables, fusible, rele, relay, corto circuito, instalacion electrica', 'fusible, rele, cable'),
        ('switch', 'Switch y botones', 'switch, chapa de contacto, boton, pito, bocina, claxon', 'switch, pito, bocina, boton'),
    ]),
    ('frenos_del', 'Frenos delanteros', 'freno delantero, frenos delanteros, freno de adelante', [
        ('pastillas_del', 'Pastillas delanteras', 'pastillas, frenos, no frena, ruido al frenar, chilla al frenar, pastilla', 'pastilla freno'),
        ('disco_del', 'Disco delantero', 'disco, rectificar disco, disco doblado, vibra al frenar', 'disco freno'),
        ('bomba_del', 'Bomba y líquido (delantero)', 'bomba de freno, liquido de frenos, purgar, esponjoso, bomba', 'liquido frenos, bomba freno, dot'),
    ]),
    ('frenos_tras', 'Frenos traseros', 'freno trasero, frenos traseros, freno de atras', [
        ('zapatas_tras', 'Zapatas / pastillas traseras', 'zapatas, bandas, freno trasero, pastillas traseras', 'zapata, banda freno, pastilla freno'),
        ('tambor_disco_tras', 'Tambor o disco trasero', 'tambor, disco trasero', 'tambor, disco freno'),
    ]),
    ('suspension_del', 'Suspensión delantera', 'suspension delantera, barras, telescopicas, horquilla, bota aceite de barras', [
        ('barras', 'Barras y retenes', 'barras, retenes de barra, telescopicas, horquilla, suspension delantera', 'reten barra, barra suspension'),
        ('aceite_barras', 'Aceite de barras', 'aceite de barras, aceite de suspension', 'aceite suspension, aceite barras'),
    ]),
    ('suspension_tras', 'Suspensión trasera', 'suspension trasera, amortiguador, shock', [
        ('amortiguadores', 'Amortiguadores', 'amortiguador, shock, suspension trasera, rebota', 'amortiguador, shock'),
        ('basculante', 'Basculante y bujes', 'basculante, bujes, tijera, juego trasero', 'buje basculante, buje'),
    ]),
    ('transmision', 'Transmisión', 'transmision, kit de arrastre, relacion', [
        ('cadena', 'Cadena', 'cadena, cadena floja, lubricar cadena, tension de cadena', 'cadena'),
        ('kit_arrastre', 'Piñón y catalina', 'pinon, catalina, kit de arrastre, relacion, arrastre', 'pinon, catalina, kit arrastre'),
        ('cambios', 'Caja de cambios', 'caja de cambios, no entra cambio, cambios duros, se sale la marcha, pedal de cambios', 'pedal cambios, caja cambios'),
    ]),
    ('llanta_del', 'Llanta delantera', 'llanta delantera, rueda delantera', [
        ('neumatico_del', 'Neumático delantero', 'llanta, neumatico, llanta delantera, pinchazo, goma', 'llanta, neumatico, tubo'),
        ('rodamientos_del', 'Rodamientos delanteros', 'rodamiento, ruido en rueda, cojinete de rueda delantero', 'rodamiento'),
    ]),
    ('llanta_tras', 'Llanta trasera', 'llanta trasera, rueda trasera', [
        ('neumatico_tras', 'Neumático trasero', 'llanta, neumatico, llanta trasera, pinchazo, goma', 'llanta, neumatico, tubo'),
        ('rodamientos_tras', 'Rodamientos traseros', 'rodamiento, ruido en rueda, cojinete de rueda trasero', 'rodamiento'),
    ]),
    ('direccion', 'Dirección y mandos', 'direccion, manubrio, manillar, mandos', [
        ('cojinetes_dir', 'Cojinetes de dirección', 'cojinetes de direccion, direccion dura, juego en direccion, copas de direccion', 'cojinete direccion, copa direccion'),
        ('manijas_cables', 'Manijas y cables', 'manijas, cable de acelerador, cable de embrague, guaya, manija', 'cable, guaya, manija'),
        ('espejos', 'Espejos y puños', 'espejos, punos, puño, retrovisor', 'espejo, puño'),
    ]),
    ('escape', 'Escape', 'escape, mofle, silenciador, tubo de escape', [
        ('silenciador', 'Silenciador / mofle', 'mofle, silenciador, escape, ruido de escape, humo', 'mofle, silenciador, escape'),
    ]),
    ('combustible', 'Tanque y combustible', 'tanque, gasolina, combustible, tanque de gasolina', [
        ('tanque', 'Tanque', 'tanque, fuga de gasolina, tapa de tanque', 'tanque'),
        ('llave_filtro_gas', 'Llave y filtro de gasolina', 'llave de gasolina, filtro de gasolina, bomba de gasolina, no llega gasolina', 'filtro gasolina, bomba gasolina, llave gasolina'),
    ]),
    ('carroceria', 'Carrocería y asiento', 'carroceria, plasticos, asiento, guardafango, carenaje, pintura', [
        ('asiento', 'Asiento', 'asiento, tapizado, sillin', 'asiento, tapiz'),
        ('plasticos', 'Plásticos y guardafangos', 'plasticos, carenaje, guardafango, tapa lateral, golpe, caida', 'guardafango, carenaje, plastico'),
    ]),
    ('tablero', 'Tablero', 'tablero, velocimetro, tacometro, indicadores, odometro', [
        ('velocimetro', 'Velocímetro e indicadores', 'velocimetro, tacometro, indicadores, odometro, tablero apagado', 'velocimetro, tacometro, tablero'),
    ]),
]

# Paquetes: lo que se marca cuando el cliente pide un servicio "paquete"
PAQUETES = {
    'mantenimiento_general': {
        'frases': ['mantenimiento general', 'mantenimiento completo', 'servicio general', 'revision general',
                   'revision completa', 'mantenimiento preventivo', 'servicio completo', 'chequeo general'],
        'partes': ['aceite_motor', 'filtro_aire', 'bujia', 'carburacion', 'pastillas_del', 'zapatas_tras',
                   'cadena', 'kit_arrastre', 'bateria', 'luces', 'neumatico_del', 'neumatico_tras',
                   'amortiguadores', 'barras', 'cojinetes_dir', 'manijas_cables'],
    },
    'cambio_aceite': {
        'frases': ['cambio de aceite', 'cambiar aceite', 'aceite y filtro', 'servicio de aceite'],
        'partes': ['aceite_motor'],
    },
    'afinamiento': {
        'frases': ['afinamiento', 'afinar', 'sincronizacion', 'puesta a punto'],
        'partes': ['bujia', 'filtro_aire', 'carburacion', 'aceite_motor', 'distribucion'],
    },
    'frenos': {
        'frases': ['revision de frenos', 'cambio de frenos', 'cambio de pastillas', 'frenos'],
        'partes': ['pastillas_del', 'disco_del', 'bomba_del', 'zapatas_tras', 'tambor_disco_tras'],
    },
}
