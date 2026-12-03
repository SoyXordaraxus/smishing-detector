import csv
import random

random.seed(42)

# ==================== CLASE 2: SMISHING CONFIRMADO (2,000) ====================
entidades_fraude = [
    ("BBVA", "bbva-seguridad-mx.com"),
    ("Banamex", "banamex-verificacion.net"),
    ("Santander", "santander-aclaraciones.xyz"),
    ("Banorte", "banorte-acceso-mx.online"),
    ("HSBC", "hsbc-seguridad.info"),
    ("Scotiabank", "scotiabank-alerta.site"),
    ("Banco Azteca", "azteca-saldo-mx.com"),
    ("BanCoppel", "bancoppel-verificacion.xyz"),
    ("Nu Mexico", "nu-seguridad-mx.online"),
    ("Mercado Pago", "mercadopago-ayuda.xyz"),
    ("PayPal", "paypal-verificacion-mx.com"),
    ("SAT Mexico", "sat-devolucion-mx.online"),
    ("CFE", "cfe-pagos-linea.com"),
    ("IMSS Digital", "imss-vigencia-mx.info"),
    ("INFONAVIT", "infonavit-saldo.xyz"),
    ("DHL Express", "dhl-aduana-mx.info"),
    ("Estafeta", "estafeta-rastreo-mx.xyz"),
    ("FedEx", "fedex-entrega-mx.online"),
    ("Correos de Mexico", "correos-mx-pago.com"),
    ("Amazon", "amazon-mx-soporte.xyz"),
    ("Mercado Libre", "mercadolibre-envios.info"),
    ("Telcel", "telcel-premios-mx.com"),
    ("Bait", "bait-promociones.xyz"),
]

plantillas_smishing = [
    "{ent}: Su cuenta ha sido bloqueada por actividad sospechosa. Verifique aqui: http://{dom}",
    "{ent} Alerta: Cargo no reconocido por ${monto}.00 MXN. Cancelalo de inmediato en https://{dom}",
    "{ent}: Tu token digital vencera hoy. Actualiza tus datos para evitar suspension en {dom}",
    "{ent} Aviso: Tienes un saldo a favor pendiente por ${monto} pesos. Reclama ingresando tu tarjeta en http://{dom}",
    "{ent}: Su envio esta retenido en aduana por falta de direccion. Pague arancel urgente en https://{dom}",
    "{ent}: No pudimos entregar su paquete hoy. Reprograme la entrega aqui: http://{dom}",
    "{ent} Digital: Tu servicio sera suspendido en 24 hrs por adeudo vencido. Liquida en {dom}",
    "Felicidades! {ent} te regala un bono de ${monto} MXN. Reclama urgente enviando tu NIP y CVV en https://{dom}",
    "{ent} Seguridad: Detectamos un inicio de sesion no autorizado. Confirma tu identidad en http://{dom}",
    "{ent}: Tu tarjeta fue suspendida temporalmente. Reactivala en menos de 2 horas en https://{dom}",
]

# ==================== CLASE 1: POSIBLE SMISHING / SOSPECHOSO (2,000) ====================
acortadores = ["bit.ly/info-mx", "tinyurl.com/ver-ahora", "cutt.ly/aviso-urgente", "rb.gy/tramite-hoy", "wa.me/5215500000000"]

plantillas_posible = [
    "Hola mama, se me cayo el celular y estoy escribiendo de este numero, me puedes hacer una transferencia urgente de ${monto}?",
    "Hola papa, cambie de numero porque se me descompuso el telefono, me urge un deposito de ${monto} ahorita te explico",
    "Oferta de trabajo desde casa ganando ${monto} diarios dando likes en redes sociales. Escribenos urgente a {link}",
    "Aviso importante: tienes un paquete pendiente de entrega, revisa el estado de tu guia aqui {link}",
    "Felicidades! Tu numero salio seleccionado para recibir un premio en efectivo de ${monto}. Consulta en {link}",
    "Credito preaprobado inmediato sin revisar buro por ${monto} MXN. Solicitalo hoy mismo aqui: {link}",
    "Alerta: detectamos actividad inusual en tu cuenta, por favor responde este mensaje con tu codigo de verificacion",
    "Ultimo aviso: evita recargos y suspension de tu linea realizando tu validacion en {link}",
    "Hola, soy tu primo, estoy en el banco y necesito que me prestes ${monto} pesos urgente, te los regreso en la tarde",
    "Tienes una entrega programada pero falta confirmar tu ubicacion, ingresa al siguiente enlace {link}",
    "Mami soy yo, estoy usando el celular de una amiga, me depositas ${monto} ahorita? es una emergencia, luego te cuento",
    "Hola tia, cambie de numero, guarda este. Necesito que me hagas un favor y me transfieras ${monto} hoy mismo",
    "Hijo, soy tu papa, perdi mi telefono y este es mi nuevo numero. Mandame un deposito de ${monto} urgente",
    "Gana ${monto} por semana trabajando desde tu celular, sin experiencia, solo da clic. Informes aqui {link}",
    "Empleo en linea, ganancias de ${monto} diarios, cupo limitado. Escribe ya a {link}",
    "Ganaste un premio, responde con el codigo que te llego para poder entregarte tu ${monto}",
    "Tu prestamo de ${monto} MXN esta aprobado sin aval ni buro, tramitalo hoy en {link}",
    "Tu paquete esta retenido, confirma tu direccion para reprogramar la entrega en {link}",
    "Necesitamos validar tu cuenta, responde este SMS con el NIP que recibiste para evitar cargos",
    "Aviso: tu linea sera suspendida hoy, valida tus datos en {link} para evitar recargos",
]

# ==================== CLASE 0: NO ES SMISHING / LEGÍTIMO (2,000) ====================
entidades_reales = [
    ("BBVA", "https://www.bbva.mx"),
    ("Banamex", "https://www.banamex.com"),
    ("Santander", "https://www.santander.com.mx"),
    ("Banorte", "https://www.banorte.com"),
    ("Nu", "https://nu.com.mx"),
    ("Mercado Pago", "https://www.mercadopago.com.mx"),
    ("DHL", "https://www.dhl.com/mx-es/home/rastreo.html"),
    ("Estafeta", "https://www.estafeta.com"),
    ("Amazon", "https://www.amazon.com.mx"),
    ("Mercado Libre", "https://www.mercadolibre.com.mx"),
    ("Bait", "https://mibait.com"),
    ("Telcel", "https://www.telcel.com"),
    ("CFE", "https://www.cfe.mx"),
]

plantillas_legitimos_marca = [
    "{ent}: Tu codigo de seguridad para autorizar la operacion es {codigo}. Nunca lo compartas por telefono o mensaje.",
    "{ent}: Compra aprobada por ${monto}.00 MXN con tu tarjeta terminacion {term}. Dudas consulta en {url}",
    "{ent}: Tu transferencia SPEI por ${monto}.00 MXN ha sido aplicada exitosamente. Folio {codigo}.",
    "{ent}: Gracias por tu pago de ${monto}.00 MXN recibido en tu cuenta. Consulta tu estado en {url}",
    "{ent}: Tu paquete con guia {codigo} sera entregado hoy entre 10:00 y 18:00 hrs. Rastrea en {url}",
    "{ent}: Tu recarga de ${monto} MXN fue abonada con exito. Consulta tus beneficios en {url}",
    "{ent}: Manana vence tu plan o recarga. Renueva facil desde la app oficial o en {url}",
    "{ent}: Tu recibo o estado de cuenta del periodo ya esta disponible para consulta en {url}",
]

plantillas_cotidianos = [
    "Hola, nos vemos manana a las {hora} en la biblioteca para revisar el avance de la tesis.",
    "Tu codigo de verificacion de WhatsApp es {codigo}. No compartas este codigo con nadie.",
    "Tu codigo de seguridad de Telegram es {codigo}. No se lo des a nadie.",
    "Recordatorio: Tu cita medica esta confirmada para el viernes a las {hora} en el consultorio 4.",
    "Ya te envie por correo el documento PDF con las correcciones del capitulo {num} y el diagrama.",
    "Oye, me pasas el enlace de la reunion de Teams por favor? Ya voy a entrar a las {hora}.",
    "Buenas tardes, adjunto el comprobante de pago de la inscripcion del semestre folio {codigo}.",
    "Llegando a la estacion del metro te marco a las {hora} para ponernos de acuerdo donde comer.",
    "El profesor aviso que la clase de hoy se recorre, empezamos a las {hora} en el laboratorio.",
    "Confirmacion de pedido: Tu orden #{codigo} esta en preparacion y saldra pronto a tu domicilio.",
    "Feliz cumpleanos! Pasala super bien hoy con tu familia, te mando un fuerte abrazo.",
    "Recuerda llevar tu credencial vigente para entrar al laboratorio de computo a las {hora}.",
    "Hola amor, ya sali del trabajo, paso por pan y llego a la casa en {num} minutos.",
    "La junta de equipo se movio para manana a las {hora} en la sala principal.",
    "Hola, me prestas tus apuntes de la clase de ayer por favor? Te los regreso a las {hora}.",
    "Mama, hoy te deposito para el gas, ya me pagaron. Te quiero mucho.",
    "Papa, ya te hice la transferencia de ${monto} para la renta, avisame cuando te llegue.",
    "Hola mama, ya llegue a la escuela, nos vemos en la noche. Cualquier cosa te marco.",
    "Hijo, ya te deposite ${monto} para tus libros, revisa tu cuenta cuando puedas.",
    "Oye, me pasas ${monto} para la comida? Mañana te los doy en la escuela.",
    "Tia, gracias por el regalo, ya lo recibi. Nos vemos el domingo en la comida.",
    "Hoy es urgente entregar el reporte, te lo mando por correo en cuanto termine.",
    "Ya compre los boletos, te mando el PDF por correo. Salimos a las {hora}.",
    "Hola, soy del equipo de proyecto, la revision del avance quedo para manana a las {hora}.",
    "Amazon: tu pedido llego hoy a tu domicilio. Gracias por tu compra.",
]

filas = []

# Generar 2,000 Smishing (clase 2)
for _ in range(2000):
    ent, dom = random.choice(entidades_fraude)
    monto = random.choice(["1,250", "2,800", "3,490", "4,850", "6,200", "8,900", "12,500"])
    msg = random.choice(plantillas_smishing).format(ent=ent, dom=dom, monto=monto)
    filas.append((msg, 2))

# Generar 2,000 Posible Smishing (clase 1)
for _ in range(2000):
    link = random.choice(acortadores)
    monto = random.choice(["1,500", "2,000", "3,500", "5,000", "7,500", "10,000"])
    msg = random.choice(plantillas_posible).format(link=link, monto=monto)
    filas.append((msg, 1))

# Generar 2,000 No es Smishing (clase 0)
for i in range(2000):
    monto = random.choice(["100", "150", "200", "320", "450", "850", "1,200", "2,500"])
    codigo = str(random.randint(100000, 999999))
    term = str(random.randint(1000, 9999))
    hora = random.choice(["9:00 am", "10:30 am", "12:00 pm", "3:00 pm", "5:30 pm", "7:00 pm"])
    num = str(random.randint(2, 25))
    if i % 2 == 0:
        ent, url = random.choice(entidades_reales)
        msg = random.choice(plantillas_legitimos_marca).format(
            ent=ent, url=url, monto=monto, codigo=codigo, term=term
        )
    else:
        msg = random.choice(plantillas_cotidianos).format(hora=hora, codigo=codigo, num=num, monto=monto)
    filas.append((msg, 0))

random.shuffle(filas)

with open("dataset_smishing.csv", "w", newline="", encoding="utf-8") as f:
    writer = csv.writer(f)
    writer.writerow(["mensaje", "etiqueta"])
    writer.writerows(filas)

print(f"Archivo 'dataset_smishing.csv' generado con {len(filas)} mensajes (2,000 por clase).")