"""Árbol de partes de la moto y diccionario de cómo la gente llama a cada cosa.

Cada zona (padre) se dibuja en el SVG de la orden de trabajo; sus hijos son las partes concretas.
  hijo = (codigo, nombre, "como lo dice el cliente / mecánico (sinónimos, jerga, errores comunes)", "qué buscar en el inventario")
El texto se compara sin tildes ni mayúsculas, y tolera plurales y errores de tipeo. Se puede
seguir ampliando desde el admin (Partes de la moto) sin tocar código.
"""

ZONAS = [
    # (codigo_zona, nombre, frases que nombran TODA la zona, [hijos])
    ('motor', 'Motor', 'revision del motor, revision de motor, motor completo, reparacion de motor, reparacion del motor, '
                       'overhaul, ruido de motor, ruido en el motor, motor fundido, motor golpea, motor suena', [
        ('aceite_motor', 'Aceite y filtro de aceite',
         'aceite, cambio de aceite, cambiar aceite, lubricante, filtro de aceite, filtro aceite, aceite de motor, '
         'servicio de aceite, nivel de aceite, bota aceite, consume aceite, aceite sucio, motul, castrol, shell, mobil', 'aceite, filtro aceite'),
        ('filtro_aire', 'Filtro de aire',
         'filtro de aire, filtro aire, aire, caja de aire, airbox, esponja del filtro, limpiar filtro', 'filtro aire'),
        ('carburacion', 'Carburador / inyección',
         'carburador, carburadora, carbu, inyeccion, inyector, inyectores, cuerpo de aceleracion, cuerpo de inyeccion, '
         'acelerador, ahoga, ahogada, se ahoga, calibracion, limpieza de carburador, limpiar carburador, surtidor, chicler, '
         'flotador, aguja, bomba de aceleracion, falla al acelerar, pierde fuerza, jalonea, no acelera, tironea', 'carburador, inyector, kit carburador, surtidor'),
        ('embrague', 'Embrague (clutch)',
         'embrague, clutch, croche, cloche, patina, se patina, discos de embrague, disco de embrague, platos de embrague, '
         'campana, campana de embrague, resortes de embrague, cable de embrague, no entra cambio, juego de embrague', 'embrague, clutch, disco embrague, campana'),
        ('distribucion', 'Distribución y válvulas',
         'distribucion, valvulas, valvula, cadenilla, cadena de distribucion, tensor, tensor de cadenilla, regulacion de valvulas, '
         'calibrar valvulas, arbol de levas, arbol de leva, balancines, balancin, ruido arriba, ruido en la culata, tapping', 'cadenilla, tensor, valvula, arbol levas, balancin'),
        ('piston_cilindro', 'Pistón, aros y cilindro',
         'piston, pistones, aros, anillos, anillos de piston, cilindro, camisa, kit de motor, reparacion de cilindro, '
         'humo azul, quema aceite, pierde compresion, compresion, rectificacion, rectificar cilindro, medio motor', 'piston, aros, cilindro, kit cilindro'),
        ('culata', 'Culata y empaques',
         'culata, empaque de culata, junta de culata, tapa de culata, cabeza, cabezote, bota agua, recalentamiento por culata', 'culata, empaque culata'),
        ('ciguenal', 'Cigüeñal y bielas',
         'cigueñal, cigüeñal, cigueñal, biela, bielas, cojinetes de biela, cojinetes de bancada, bancada, volante del motor, ruido abajo, motor golpea abajo', 'cigueñal, biela, cojinete'),
        ('empaques', 'Empaques, retenes y fugas',
         'empaque, empaques, fuga, fugas, retenes, reten, sello, sellos, bota aceite, chorrea aceite, juego de empaques, tapa izquierda, tapa derecha, empaque de tapa, sellar', 'empaque, reten, kit empaques'),
        ('refrigeracion', 'Refrigeración',
         'radiador, refrigerante, agua del motor, calienta, se calienta, sobrecalienta, recalentamiento, ventilador, termostato, bomba de agua, mangueras de agua', 'refrigerante, radiador, termostato'),
    ]),

    ('electrico', 'Sistema eléctrico',
     'sistema electrico, revision del sistema electrico, revision electrica, revision de sistema electrico, problema electrico, '
     'problemas electricos, falla electrica, fallas electricas, falla en el sistema electrico, parte electrica, electricidad, '
     'electrico, electrica, no tiene corriente, se quedo sin corriente, scanner de la moto, diagnostico electrico, instalacion de accesorios electricos', [
        ('bateria', 'Batería',
         'bateria, baterias, acumulador, se descarga, descarga, se descargo, no carga la bateria, sin corriente, no hay corriente, '
         'bornes, terminales de bateria, bateria sulfatada, sulfatada, bateria muerta, cambio de bateria, bateria seca, gel', 'bateria'),
        ('arranque', 'Motor de arranque (burro)',
         'motor de arranque, burro de arranque, burro, marcha, motor de marcha, starter, no arranca, no gira el motor, solo hace clic, '
         'arranque electrico, escobillas, carbones, carbones del arranque, arranque lento, arranque duro, no prende la marcha', 'arranque, burro de arranque, carbones'),
        ('coronilla', 'Coronilla / Bendix de arranque',
         'coronilla, coronillas, corona de arranque, corona del arranque, corona del burro, bendix, bendis, piñon de arranque, piñon del burro, '
         'engranaje de arranque, rueda libre, rueda libre de arranque, embrague de arranque, clutch de arranque, starter clutch, gear de arranque, '
         'doble piñon, piñon loco, engrane de arranque, volante de arranque, no engrana el arranque', 'coronilla, bendix, rueda libre, pinon arranque'),
        ('rele_arranque', 'Relé / automático de arranque',
         'rele de arranque, relay de arranque, automatico de arranque, automatico, solenoide, selenoide, solenoide de arranque, '
         'rele, relay, rele de la marcha, clic al arrancar, relay principal', 'rele, solenoide, automatico arranque'),
        ('carga', 'Estator / magneto (carga)',
         'estator, estatores, magneto, magnetos, bobinas del estator, bobina de carga, generador, alternador, volante magnetico, rotor, '
         'no carga, no carga la bateria, carga de bateria, sistema de carga, bobinado, quemado el estator, estator quemado, tapa del estator', 'estator, magneto, volante magnetico, rotor'),
        ('regulador', 'Regulador / rectificador',
         'regulador, rectificador, regulador rectificador, regulador de voltaje, rectificador regulador, regulador de carga, '
         'quema focos, se queman los focos, sobrecarga, voltaje alto, voltaje bajo, 14 voltios, regulador quemado', 'regulador, rectificador'),
        ('bobina_cdi', 'Bobina de alta (encendido)',
         'bobina, bobina de alta, bobina de encendido, bobina de chispa, pipa, pipa de bujia, cable de bujia, capuchon, capuchon de bujia, '
         'sin chispa, no hay chispa, chispa debil, falla de encendido, bobina quemada, tapon de bujia', 'bobina, pipa bujia, cable bujia'),
        ('cdi', 'CDI / ECU (módulo de encendido)',
         'cdi, c.d.i, ecu, modulo de encendido, caja de encendido, computadora, computadora de la moto, cerebro, caja cdi, unidad de encendido, '
         'modulo, caja electronica, caja negra, quemado el cdi, cdi quemado', 'cdi, ecu, modulo encendido'),
        ('captor', 'Bobina captora / pulsador',
         'bobina captora, captora, pulsador, pulsadora, pulser, pulsar, sensor de cigueñal, sensor ckp, captor, pickup, bobina de pulsos, '
         'sensor de posicion, sensor de giro', 'captora, pulsador, sensor cigueñal'),
        ('bujia', 'Bujía',
         'bujia, bujias, buji, spark plug, no prende, no enciende, no arranca en frio, falla al encender, fallas, falla de encendido, '
         'jalonea, tironea, apaga, se apaga, se apaga solo, humo negro, electrodo, cambio de bujia, calibrar bujia, afinar', 'bujia'),
        ('luces', 'Faro y luces delanteras',
         'faro, farola, farol, luz delantera, luces, luz alta, luz baja, bombillo, bombillos, foco, focos, foco delantero, led, leds, '
         'no alumbra, alumbra poco, faro quemado, foco quemado, luces de la moto, regulacion de luces, regular luces, faro delantero, halogeno, xenon', 'foco, faro, bombillo, led'),
        ('stop', 'Stop / luz trasera',
         'stop, stops, luz trasera, luz de freno, foco trasero, farola trasera, farol trasero, luz de stop, luz de atras, no prende el stop, stop quemado, placa luz', 'stop, foco trasero, luz trasera'),
        ('direccionales', 'Direccionales / intermitentes',
         'direccionales, direccional, intermitentes, intermitente, giros, luces de giro, luz de giro, parqueo, luces de parqueo, parqueadero, '
         'estacionarias, guiños, cocuyos, no parpadean, direccional quemada', 'direccional, intermitente'),
        ('flasher', 'Flasher (relé de direccionales)',
         'flasher, flaser, flasher de direccionales, relay de direccionales, rele de direccionales, intermitencia, parpadeo, '
         'parpadea rapido, no parpadea, direccionales no funcionan', 'flasher, flaser, rele direccional'),
        ('bocina', 'Pito / bocina',
         'pito, pitos, bocina, claxon, claxón, corneta, no pita, no pitan, no suena, no suena el pito, no suena el pito, pito dañado, bocina dañada, horn', 'pito, bocina, claxon'),
        ('switch', 'Switch, chapa y botones',
         'switch, suiche, swiche, suich, chapa de contacto, chapa, contacto, llave de contacto, llave, boton de arranque, botones, '
         'interruptor, interruptores, comando izquierdo, comando derecho, mando de luces, kill switch, boton de pare, boton de parada, boton de luces, switch de luces, caballete sensor', 'switch, chapa contacto, interruptor, boton'),
        ('cableado', 'Cableado, fusibles y conectores',
         'cableado, cables, instalacion electrica, instalacion, arnes, arnés, mazo de cables, corto, corto circuito, cortocircuito, '
         'fusible, fusibles, caja de fusibles, portafusible, empalmes, conectores, conector, cable quemado, cables sueltos, '
         'cable pelado, derretido, se quema el fusible, falso contacto, mal contacto, masa, tierra, polo a tierra', 'fusible, cable, conector, arnes'),
        ('sensores', 'Sensores y testigos',
         'sensor, sensores, sensor de temperatura, sensor tps, tps, sensor de caballete, sensor de nivel, sensor de aceite, sensor de gasolina, '
         'aforador, flotador de gasolina, testigo, testigos, luz de check, check engine, luz del tablero, sensor de oxigeno, sonda lambda, sensor map, '
         'sensor de velocidad, sensor abs, abs', 'sensor, aforador, sonda'),
    ]),

    ('frenos_del', 'Frenos delanteros',
     'freno delantero, frenos delanteros, freno de adelante, frenos de adelante, freno de la rueda delantera', [
        ('pastillas_del', 'Pastillas delanteras',
         'pastillas, pastilla, pastillas de freno, frenos, no frena, frena poco, ruido al frenar, chilla al frenar, chillan los frenos, '
         'chirrian, cambio de pastillas, pastillas gastadas, pastillas delanteras, freno suave', 'pastilla freno'),
        ('disco_del', 'Disco delantero',
         'disco, discos, disco de freno, rectificar disco, disco doblado, disco rayado, vibra al frenar, la moto vibra al frenar, disco delantero, rotor de freno', 'disco freno'),
        ('bomba_del', 'Bomba, líquido y mangueras (delantero)',
         'bomba de freno, bomba de frenos, liquido de frenos, liquido de freno, purgar, purga, purgar frenos, esponjoso, freno esponjoso, bomba, '
         'manguera de freno, caliper, calibrador, bombin, bombín, pistones del caliper, dot 3, dot 4, cambio de liquido de frenos', 'liquido frenos, bomba freno, dot, manguera freno'),
    ]),
    ('frenos_tras', 'Frenos traseros', 'freno trasero, frenos traseros, freno de atras, frenos de atras', [
        ('zapatas_tras', 'Zapatas / pastillas traseras',
         'zapatas, zapata, bandas, banda de freno, bandas de freno, freno trasero, pastillas traseras, cambio de zapatas, cambio de bandas, freno de tambor, frena poco atras', 'zapata, banda freno, pastilla freno'),
        ('tambor_disco_tras', 'Tambor o disco trasero',
         'tambor, tambor trasero, disco trasero, rectificar tambor, tambor rayado, freno trasero chilla', 'tambor, disco freno'),
    ]),
    ('suspension_del', 'Suspensión delantera',
     'suspension delantera, revision de suspension delantera, suspension de adelante', [
        ('barras', 'Barras y retenes',
         'barras, barra, retenes de barra, retenes de las barras, telescopicas, telescopica, horquilla, suspension delantera, bota aceite de barras, '
         'barras botan aceite, barras dobladas, barra doblada, golpea la suspension, rebota adelante', 'reten barra, barra suspension, kit barra'),
        ('aceite_barras', 'Aceite de barras',
         'aceite de barras, aceite de suspension, aceite de las barras, aceite hidraulico, suspension dura, suspension blanda, cambio aceite barras', 'aceite suspension, aceite barras'),
    ]),
    ('suspension_tras', 'Suspensión trasera', 'suspension trasera, suspension de atras, revision de suspension trasera', [
        ('amortiguadores', 'Amortiguadores',
         'amortiguador, amortiguadores, shock, shocks, suspension trasera, rebota, rebota atras, resorte, resortes, monoshock, mono shock, '
         'amortiguador de atras, amortiguador reventado, golpea atras, se hunde atras', 'amortiguador, shock, resorte'),
        ('basculante', 'Basculante y bujes',
         'basculante, bujes, buje, tijera, juego trasero, buje de basculante, swing arm, swingarm, balancin trasero, cojinetes de basculante, rodillos de basculante, la rueda se mueve de lado', 'buje basculante, buje, tijera'),
    ]),
    ('transmision', 'Transmisión', 'transmision, revision de transmision, kit de arrastre completo, relacion completa', [
        ('cadena', 'Cadena',
         'cadena, cadena floja, cadena templada, lubricar cadena, engrasar cadena, tension de cadena, templar cadena, cadena de arrastre, '
         'cambio de cadena, cadena reventada, cadena seca, suena la cadena', 'cadena'),
        ('kit_arrastre', 'Piñón y catalina',
         'pinon, piñon, catalina, kit de arrastre, relacion, arrastre, cambio de relacion, juego de arrastre, sprocket, corona, corona trasera, '
         'dientes, dientes gastados, platillo', 'pinon, catalina, kit arrastre'),
        ('cambios', 'Caja de cambios',
         'caja de cambios, caja, no entra cambio, no entran los cambios, cambios duros, se sale la marcha, se sale el cambio, pedal de cambios, '
         'pedal de cambio, selector, selector de cambios, horquillas de caja, marchas, engranajes de caja, salta la marcha, no pasa de primera', 'pedal cambios, caja cambios, selector'),
    ]),
    ('llanta_del', 'Llanta delantera', 'llanta delantera, rueda delantera, llanta de adelante', [
        ('neumatico_del', 'Neumático / llanta delantera',
         'llanta, llantas, neumatico, neumaticos, llanta delantera, pinchazo, se pincho, pinchada, goma, gomas, caucho, cauchos, tubo, tubo de llanta, '
         'neumatico delantero, cambio de llanta, parchar, parche, desbalanceada, balanceo, rin, rines, aro, aros de la moto, llanta lisa, llanta gastada', 'llanta, neumatico, tubo, rin'),
        ('rodamientos_del', 'Rodamientos / ruedas delanteras',
         'rodamiento, rodamientos, ruido en rueda, cojinete de rueda delantero, balinera, balineras, rulimanes, rulimán, rulimanes, rodamiento delantero, '
         'juego en la rueda, rueda floja, eje de rueda, cuenta de rueda', 'rodamiento, balinera'),
    ]),
    ('llanta_tras', 'Llanta trasera', 'llanta trasera, rueda trasera, llanta de atras', [
        ('neumatico_tras', 'Neumático / llanta trasera',
         'llanta, llantas, neumatico, neumaticos, llanta trasera, pinchazo, se pincho, goma, gomas, caucho, cauchos, tubo, tubo de llanta, '
         'neumatico trasero, cambio de llanta, parchar, balanceo, rin, rines, llanta lisa, llanta gastada', 'llanta, neumatico, tubo, rin'),
        ('rodamientos_tras', 'Rodamientos / ruedas traseras',
         'rodamiento, rodamientos, ruido en rueda, cojinete de rueda trasero, balinera, balineras, rulimanes, rodamiento trasero, '
         'rueda floja, eje trasero, porta catalina, flange', 'rodamiento, balinera, flange'),
    ]),
    ('direccion', 'Dirección y mandos', 'direccion, revision de direccion, mandos, manubrio, manillar', [
        ('cojinetes_dir', 'Cojinetes de dirección',
         'cojinetes de direccion, cojinete de direccion, direccion dura, juego en direccion, copas de direccion, direccion floja, '
         'la moto se va de lado, se mueve el manubrio, ruido en la direccion, tijas, tija, tijera de direccion, conos de direccion, balineras de direccion', 'cojinete direccion, copa direccion, conos direccion'),
        ('manijas_cables', 'Manijas y cables',
         'manijas, manija, cable de acelerador, cable de embrague, cable de freno, guaya, guayas, guaya de acelerador, guaya de embrague, '
         'manija de freno, manija de embrague, palanca, palancas, cable roto, cable duro, acelerador duro, puño de acelerador', 'cable, guaya, manija, palanca'),
        ('espejos', 'Espejos y puños',
         'espejos, espejo, retrovisor, retrovisores, puños, puño, grips, grip, protector de manos, tapones de manubrio, contrapesos', 'espejo, puño, grip'),
    ]),
    ('escape', 'Escape', 'escape, revision del escape, sistema de escape', [
        ('silenciador', 'Silenciador / mofle',
         'mofle, mofles, silenciador, escape, exosto, exhosto, tubo de escape, ruido de escape, humo, escape roto, escape suelto, escape tapado, '
         'sonido fuerte, escape abierto, cambio de mofle, colector, catalizador, aspiracion', 'mofle, silenciador, escape, colector'),
    ]),
    ('combustible', 'Tanque y combustible', 'tanque, gasolina, combustible, sistema de combustible, tanque de gasolina', [
        ('tanque', 'Tanque',
         'tanque, tanque de gasolina, fuga de gasolina, tapa de tanque, tapa del tanque, tanque oxidado, tanque abollado, huele a gasolina, pintura del tanque', 'tanque, tapa tanque'),
        ('llave_filtro_gas', 'Llave, bomba y filtro de gasolina',
         'llave de gasolina, filtro de gasolina, bomba de gasolina, no llega gasolina, llave de combustible, mangueras de gasolina, manguera de gasolina, '
         'se queda sin gasolina, reserva, aforo, bomba de combustible, filtro de combustible', 'filtro gasolina, bomba gasolina, llave gasolina, manguera gasolina'),
    ]),
    ('carroceria', 'Carrocería y asiento', 'carroceria, plasticos, revision de carroceria', [
        ('asiento', 'Asiento',
         'asiento, tapizado, sillin, silla, forro del asiento, espuma, asiento roto, asiento flojo, retapizar, cambio de forro', 'asiento, tapiz'),
        ('plasticos', 'Plásticos, carenaje y guardafangos',
         'plasticos, plastico, carenaje, carenajes, guardafango, guardafangos, tapa lateral, tapas laterales, golpe, caida, se cayo, pintura, '
         'cacha, cachas, faldon, cubierta, carcasa, colin, cola, quilla, parabrisas, visera', 'guardafango, carenaje, plastico, tapa lateral'),
    ]),
    ('tablero', 'Tablero', 'tablero, revision de tablero, panel de instrumentos', [
        ('velocimetro', 'Velocímetro e indicadores',
         'velocimetro, velocímetro, tacometro, tacómetro, indicadores, odometro, kilometraje, tablero apagado, tablero no prende, '
         'cuenta kilometros, reloj, instrumentos, display, pantalla, cable de velocimetro, aguja', 'velocimetro, tacometro, tablero'),
    ]),
]

# Paquetes: lo que se marca cuando el cliente pide un servicio "paquete"
PAQUETES = {
    'mantenimiento_general': {
        'frases': ['mantenimiento general', 'mantenimiento completo', 'servicio general', 'revision general',
                   'revision completa', 'mantenimiento preventivo', 'servicio completo', 'chequeo general',
                   'mantenimiento', 'chequeo completo', 'revision de rutina', 'servicio de 5000', 'servicio de mantenimiento'],
        'partes': ['aceite_motor', 'filtro_aire', 'bujia', 'carburacion', 'pastillas_del', 'zapatas_tras',
                   'cadena', 'kit_arrastre', 'bateria', 'luces', 'stop', 'direccionales', 'neumatico_del', 'neumatico_tras',
                   'amortiguadores', 'barras', 'cojinetes_dir', 'manijas_cables', 'embrague'],
    },
    'cambio_aceite': {
        'frases': ['cambio de aceite', 'cambiar aceite', 'aceite y filtro', 'servicio de aceite', 'cambio aceite'],
        'partes': ['aceite_motor'],
    },
    'afinamiento': {
        'frases': ['afinamiento', 'afinar', 'sincronizacion', 'puesta a punto', 'afinacion', 'tune up', 'tuneo'],
        'partes': ['bujia', 'filtro_aire', 'carburacion', 'aceite_motor', 'distribucion', 'cadena'],
    },
    'frenos': {
        'frases': ['revision de frenos', 'cambio de frenos', 'cambio de pastillas', 'frenos'],
        'partes': ['pastillas_del', 'disco_del', 'bomba_del', 'zapatas_tras', 'tambor_disco_tras'],
    },
    'no_enciende': {
        'frases': ['no prende', 'no enciende', 'no arranca', 'no da arranque', 'no hace nada', 'esta muerta', 'moto muerta'],
        'partes': ['bateria', 'arranque', 'coronilla', 'rele_arranque', 'bujia', 'bobina_cdi', 'cdi', 'switch', 'cableado', 'llave_filtro_gas'],
    },
    'luces_completas': {
        'frases': ['luces de la moto', 'todas las luces', 'revision de luces', 'sistema de luces', 'no funcionan las luces', 'se fueron las luces'],
        'partes': ['luces', 'stop', 'direccionales', 'flasher', 'switch', 'cableado', 'bateria', 'regulador'],
    },
}
