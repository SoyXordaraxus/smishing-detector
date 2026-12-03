# -*- coding: utf-8 -*-
"""
detector_hibrido.py  ·  MotorSmishingHibrido v2 (Autocontenido)
================================================================
Texto + capturas de pantalla (OCR / QR / logotipos) + URLs.
Incluye el núcleo de normalización importado directamente por entrenar.py.
"""
import os
import re
import csv
import json
import sqlite3
import tempfile
import unicodedata
from datetime import datetime
from urllib.parse import urlparse, parse_qs, unquote

import joblib
import numpy as np
from scipy.sparse import hstack
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

try:
    import cv2
except ImportError:
    cv2 = None  # Android (Chaquopy) sin OpenCV: se omite análisis visual

try:
    import pytesseract
except ImportError:
    pytesseract = None

VERSION_NORMALIZACION = "3"

# ═════════════════════════════ LISTAS DE DOMINIOS ═════════════════════════════
DOMINIOS_OFICIALES = {
    "BBVA": ["bbva.mx", "bbva.com"],
    "Banamex": ["banamex.com", "citibanamex.com"],
    "Santander": ["santander.com.mx", "santander.com"],
    "Banorte": ["banorte.com"],
    "HSBC": ["hsbc.com.mx", "hsbc.com"],
    "Scotiabank": ["scotiabank.com.mx", "scotiabank.com"],
    "Banco Azteca": ["bancoazteca.com.mx"],
    "BanCoppel": ["bancoppel.com", "coppel.com"],
    "Inbursa": ["inbursa.com"],
    "Nu México": ["nu.com.mx", "nubank.com.br"],
    "Mercado Pago / Mercado Libre": ["mercadopago.com.mx", "mercadolibre.com.mx", "mercadolibre.com"],
    "PayPal": ["paypal.com"],
    "DHL": ["dhl.com", "dhl.com.mx"],
    "Estafeta": ["estafeta.com"],
    "FedEx": ["fedex.com"],
    "UPS": ["ups.com"],
    "Correos de México": ["correosdemexico.gob.mx", "gob.mx"],
    "Amazon": ["amazon.com.mx", "amazon.com", "a.co"],
    "Paquetexpress": ["paquetexpress.com.mx"],
    "J&T Express": ["jtexpress.mx"],
    "Telcel": ["telcel.com"],
    "Bait": ["mibait.com"],
    "AT&T": ["att.com.mx", "att.com"],
    "Movistar": ["movistar.com.mx"],
    "CFE": ["cfe.mx", "cfe.gob.mx"],
    "SAT / Gobierno": ["sat.gob.mx", "gob.mx", "imss.gob.mx", "infonavit.org.mx"],
    "WhatsApp": ["whatsapp.com"],
    "Telegram": ["telegram.org"],
    "Liverpool": ["liverpool.com.mx"],
    "Walmart": ["walmart.com.mx", "walmart.com"],
    "Oxxo": ["oxxo.com"],
    "Netflix": ["netflix.com"],
    "Spotify": ["spotify.com"],
    "Uber": ["uber.com", "ubereats.com"],
    "Rappi": ["rappi.com.mx", "rappi.com"],
    "DiDi": ["didiglobal.com", "didi-food.com", "didi.com.mx"],
}
DOMINIOS_OFICIALES_SET = {d for ds in DOMINIOS_OFICIALES.values() for d in ds}

DOMINIOS_CONOCIDOS = {
    "youtube.com", "youtu.be", "google.com", "maps.app.goo.gl", "instagram.com", "facebook.com",
    "fb.com", "tiktok.com", "twitter.com", "x.com", "linkedin.com", "zoom.us", "microsoft.com",
    "office.com", "live.com", "apple.com", "wikipedia.org", "github.com", "coursera.org",
    "mercadolibre.com.mx", "unam.mx", "ipn.mx", "edu.mx", "gob.mx",
}

ACORTADORES = {
    "bit.ly", "bitly.com", "tinyurl.com", "goo.gl", "t.co", "ow.ly", "is.gd", "v.gd", "cutt.ly",
    "rb.gy", "shorturl.at", "tiny.cc", "rebrand.ly", "t.ly", "s.id", "lnkd.in", "buff.ly",
    "bl.ink", "clck.ru", "han.gl", "tr.ee", "qr.net", "u.to", "soo.gd", "shorturl.gg",
}
MENSAJERIA = {"wa.me", "t.me", "chat.whatsapp.com", "api.whatsapp.com", "wa.link", "telegram.me"}
HOSTS_NO_CONFIABLES = {"forms.gle", "sites.google.com", "forms.office.com"}

HOSTING_ABUSABLE = {
    "blogspot.com", "weebly.com", "wixsite.com", "wix.com", "github.io", "firebaseapp.com",
    "web.app", "netlify.app", "vercel.app", "pages.dev", "workers.dev", "herokuapp.com",
    "glitch.me", "000webhostapp.com", "godaddysites.com", "carrd.co", "linktr.ee", "bio.link",
    "notion.site", "canva.site", "dropbox.com", "1drv.ms", "sharepoint.com",
    "storage.googleapis.com", "amazonaws.com", "azurewebsites.net", "webflow.io",
    "framer.website", "trycloudflare.com", "ngrok.io", "ngrok-free.app", "onrender.com",
    "fly.dev", "repl.co", "replit.app", "typeform.com", "surveymonkey.com", "jimdofree.com",
    "mystrikingly.com", "my.canva.site", "page.link", "webcindario.com",
}

CORREOS_GRATUITOS = {
    "gmail.com", "hotmail.com", "outlook.com", "outlook.es", "yahoo.com", "yahoo.com.mx",
    "icloud.com", "live.com", "live.com.mx", "prodigy.net.mx", "proton.me", "protonmail.com",
    "aol.com", "msn.com", "hotmail.es",
}

TLDS_SOSPECHOSOS = {
    ".xyz", ".top", ".info", ".online", ".site", ".club", ".icu", ".vip", ".click", ".link",
    ".tk", ".ml", ".ga", ".cf", ".gq", ".cfd", ".sbs", ".shop", ".buzz", ".store", ".lat",
    ".cyou", ".rest", ".monster", ".work", ".support", ".help", ".today", ".fun", ".world",
    ".digital", ".pw", ".ws", ".win", ".bid", ".loan", ".men", ".stream", ".download",
    ".review", ".cam", ".space", ".website", ".host", ".life", ".mobi", ".bio", ".ink",
}

TLDS_URL = sorted(
    {
        "com.mx", "gob.mx", "org.mx", "net.mx", "edu.mx", "com", "mx", "net", "org", "info",
        "xyz", "top", "online", "site", "club", "icu", "vip", "click", "link", "ly", "co", "me",
        "tk", "ml", "ga", "cf", "gq", "sbs", "cfd", "shop", "store", "buzz", "lat", "live",
        "cc", "gy", "gd", "gle", "gl", "at", "io", "app", "dev", "page", "ws", "pw", "cyou",
        "rest", "monster", "work", "support", "help", "today", "digital", "fun", "world",
        "life", "space", "website", "tech", "host", "win", "bid", "loan", "men", "stream",
        "download", "review", "cam", "bio", "ink", "one", "biz", "us", "es", "tv", "to",
        "mobi", "gob", "edu",
    },
    key=len,
    reverse=True,
)

SUFIJOS_COMPUESTOS = {
    "com.mx", "gob.mx", "org.mx", "net.mx", "edu.mx", "com.br", "com.ar", "com.co", "com.pe",
    "com.ve", "co.uk", "org.uk", "com.au", "co.jp", "co.in", "com.cn",
}

REDIRECT_PARAMS = {
    "url", "u", "q", "redirect", "redirect_uri", "redirect_url", "redir", "next", "continue",
    "dest", "destination", "target", "to", "link", "goto", "return", "returnurl", "return_to",
    "r", "ru", "out", "href", "forward", "view", "page_url",
}

PALABRAS_ANZUELO = {
    "mx", "mexico", "mex", "seguridad", "seguro", "secure", "security", "soporte", "support",
    "alerta", "alert", "aviso", "token", "verifica", "verificacion", "verify", "verification",
    "acceso", "login", "signin", "app", "movil", "mobile", "pago", "pagos", "pay", "cuenta",
    "account", "clientes", "cliente", "aclaraciones", "aclaracion", "rastreo", "tracking",
    "envio", "envios", "entrega", "servicio", "servicios", "oficial", "official", "online",
    "web", "net", "info", "sms", "banca", "tarjeta", "bloqueo", "desbloqueo", "nip",
    "codigo", "promo", "premio", "ayuda", "help", "devolucion", "reembolso", "prime",
    "factura", "recarga", "recargas", "reclamo", "saldo", "digital", "portal", "pagina",
    "mi", "my", "el", "la", "bank", "banco", "com", "express", "pack", "paquete", "multa",
    "adeudo", "actualiza", "actualizar", "confirma", "confirmar",
}

MARCAS_HOST = {
    "BBVA": ["bbva", "bancomer"],
    "Banamex": ["banamex", "citibanamex"],
    "Santander": ["santander"],
    "Banorte": ["banorte"],
    "HSBC": ["hsbc"],
    "Scotiabank": ["scotiabank"],
    "Banco Azteca": ["bancoazteca"],
    "BanCoppel": ["bancoppel", "coppel"],
    "Inbursa": ["inbursa"],
    "Nu México": ["nubank", "numexico", "nu"],
    "Mercado Pago / Mercado Libre": ["mercadopago", "mercadolibre"],
    "PayPal": ["paypal"],
    "DHL": ["dhl"],
    "Estafeta": ["estafeta"],
    "FedEx": ["fedex"],
    "UPS": ["ups"],
    "Correos de México": ["correosdemexico", "sepomex"],
    "Amazon": ["amazon"],
    "Paquetexpress": ["paquetexpress"],
    "J&T Express": ["jtexpress"],
    "Telcel": ["telcel"],
    "Bait": ["mibait", "bait"],
    "AT&T": ["att"],
    "Movistar": ["movistar"],
    "CFE": ["cfe"],
    "SAT / Gobierno": ["sat", "imss", "infonavit"],
    "WhatsApp": ["whatsapp"],
    "Telegram": ["telegram"],
    "Liverpool": ["liverpool"],
    "Walmart": ["walmart", "bodegaaurrera"],
    "Oxxo": ["oxxo"],
    "Netflix": ["netflix"],
    "Spotify": ["spotify"],
    "Uber": ["uber"],
    "Rappi": ["rappi"],
    "DiDi": ["didi"],
}

HOMOGLIFOS = {
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "у": "y", "х": "x", "і": "i", "ѕ": "s",
    "ј": "j", "ӏ": "l", "ԁ": "d", "һ": "h", "ɡ": "g", "ɑ": "a", "ѡ": "w", "ԛ": "q", "ԝ": "w",
    "В": "B", "Е": "E", "К": "K", "М": "M", "Н": "H", "О": "O", "Р": "P", "С": "C", "Т": "T",
    "Х": "X", "А": "A", "І": "I", "Ѕ": "S", "Ј": "J",
    "Α": "A", "Β": "B", "Ε": "E", "Ζ": "Z", "Η": "H", "Ι": "I", "Κ": "K", "Μ": "M", "Ν": "N",
    "Ο": "O", "Ρ": "P", "Τ": "T", "Υ": "Y", "Χ": "X", "ο": "o", "ν": "v", "ι": "i", "ρ": "p",
}

ENTIDADES_KEYWORDS = {
    "BBVA": [r"\bbbva\b", r"\bbancomer\b"],
    "Banamex": [r"\bbanamex\b", r"\bcitibanamex\b"],
    "Santander": [r"\bsantander\b"],
    "Banorte": [r"\bbanorte\b"],
    "HSBC": [r"\bhsbc\b"],
    "Scotiabank": [r"\bscotiabank\b"],
    "Banco Azteca": [r"\bbanco\s?azteca\b", r"\bbancoazteca\b"],
    "Inbursa": [r"\binbursa\b"],
    "BanCoppel": [r"\bbancoppel\b", r"\bcoppel\b"],
    "Nu México": [r"\bnubank\b", r"\bnu\s?m[eé]xico\b"],
    "Mercado Pago / Mercado Libre": [r"\bmercado\s?pago\b", r"\bmercado\s?libre\b"],
    "PayPal": [r"\bpaypal\b"],
    "DHL": [r"\bdhl\b"],
    "Estafeta": [r"\bestafeta\b"],
    "FedEx": [r"\bfedex\b"],
    "Correos de México": [r"\bcorreos\s?de\s?mexico\b", r"\bsepomex\b"],
    "Amazon": [r"\bamazon\b"],
    "Telcel": [r"\btelcel\b"],
    "Movistar": [r"\bmovistar\b"],
    "Paquetexpress": [r"\bpaquetexpress\b"],
    "J&T Express": [r"\bj&t\b", r"\bjt express\b"],
    "Bait": [r"\bbait\b", r"\bmibait\b"],
    "AT&T": [r"\bat&t\b"],
    "CFE": [r"\bcfe\b"],
    "SAT / Gobierno": [r"\bimss\b", r"\binfonavit\b"],
    "WhatsApp": [r"\bwhatsapp\b"],
    "Telegram": [r"\btelegram\b"],
    "Liverpool": [r"\bliverpool\b"],
    "Walmart": [r"\bwalmart\b", r"\bbodega aurrera\b"],
    "Oxxo": [r"\boxxo\b"],
    "Netflix": [r"\bnetflix\b"],
    "Spotify": [r"\bspotify\b"],
    "Uber": [r"\buber\b"],
    "Rappi": [r"\brappi\b"],
    "DiDi": [r"\bdidi\s?(?:food|mx|mexico|viajes)\b"],
}

ENTIDADES_MAYUSCULAS = {
    "UPS": [r"\bUPS\b"],
    "SAT / Gobierno": [r"\bSAT\b"],
    "Nu México": [r"\bNu\b", r"\bNU\b"],
    "AT&T": [r"\bATT\b"],
    "DiDi": [r"\bDiDi\b", r"\bDIDI\b"],
}

RUTAS_SOSPECHOSAS = [
    "login", "signin", "verify", "verificar", "verificacion", "seguridad", "bloqueo",
    "desbloquear", "aclaracion", "aclaraciones", "reembolso", "devolucion", "rastreo",
    "aduana", "entrega", "pago", "actualizar", "token", "secure", "account", "cuenta",
]

PATRONES_SOCIALES = {
    "Suplantación de familiar (cambio de número / pide dinero)": [
        r"\b(mama|papa|hijo|hija|primo|prima|tio|tia|abuelo|abuela)\b.*\b(cambie de numero|nuevo numero|se me (cayo|descompuso|perdio|rompio)|estoy escribiendo de este numero)\b",
        r"\b(mama|papa|hijo|hija|primo|prima|tio|tia)\b.*\b(me urge|necesito|me puedes|me podrias|me haces|me hagas|prestes)\b.*\b(transferencia|deposito|prestes|prestame|presta|dinero)\b",
        r"\b(cambie de numero|nuevo numero)\b.*\b(transferencia|deposito|prestes|urgente)\b",
        r"\bcambie de (cel|celular|telefono|numero)\b",
        r"\b(hazme|haceme|hagame|me haces|me puedes hacer)\b.{0,30}\b(deposito|transferencia)\b.{0,60}\b(urgente|apuro|emergencia|manana te|luego te|te lo pago|te lo regreso)\b",
    ],
    "Oferta de trabajo / dinero fácil": [
        r"\b(trabajo|empleo)\b.*\b(desde casa|en linea)\b",
        r"\bganando\b.*\b(diarios|al dia|por dia|semanales)\b",
        r"\b(dando|dar)\s+likes\b",
        r"\bgana\w*\b.{0,30}\b(diarios|al dia|por dia|por semana|semanales)\b",
        r"\b(invierte|inversion)\b.{0,60}\b(gana|duplica|garantizado)\b",
        r"\b(cripto\w*|bitcoin|usdt)\b.{0,60}\b(gana\w*|rendimientos?|inversion|invierte)\b",
    ],
    "Crédito o premio sin verificar": [
        r"\bcredito\b.*\b(preaprobado|sin buro|inmediato)\b",
        r"\b(felicidades|ganaste|ganador|seleccionado)\b.*\b(premio|efectivo|regalo|bono)\b",
    ],
    "Solicita códigos o datos por mensaje": [
        r"\b(responde|envia|enviando|enviame|manda|mandando|proporciona|comparte|dame)\b.{0,40}\b(codigo|nip|cvv|token|clave)\b",
        r"\b(ingresa|captura|escribe)\b.{0,30}\b(tarjeta|nip|cvv|rfc|contrasena)\b",
        r"\bcodigo\b.{0,50}\b(por error|equivoc)\w*",
        r"\b(reenvia|reenvias|reenviar|pasame|mandame|dime)\b.{0,25}\bcodigo\b",
    ],
    "Paquete / servicio con confirmación pendiente": [
        r"\b(paquete|entrega|envio|guia)\b.*\b(confirmar|confirma|reprograma|retenid[oa]|pendiente)\b.*\b(ubicacion|direccion|enlace|link|aqui)\b",
        r"\b(suspension|suspendid[oa]|recargos)\b.*\b(validacion|verifica|enlace|aqui)\b",
    ],
    "Cuenta o servicio bloqueado con acción urgente": [
        r"\b(cuenta|tarjeta|servicio|linea|acceso)\b.{0,40}\b(bloquead[oa]|suspendid[oa]|limitad[oa]|cancelad[oa]|desactivad[oa])\b.{0,80}\b(verific\w+|actualiz\w+|reactiv\w+|confirm\w+|ingres\w+|aqui|enlace|link|llama\w*|comunic\w+)\b",
    ],
    "Amenaza legal, multa o embargo": [
        r"\b(multa|embargo|demanda|orden de (aprehension|arresto)|juzgado|fiscalia|citatorio|denuncia)\b.{0,60}\b(pagar|pago|evitar|enlace|link|aqui|llama\w*|comunic\w+)\b",
    ],
    "Pide llamar o escribir a un número desconocido": [
        r"\b(llama\w*|marca\w*|comunic\w+|escrib\w+|contacta\w*|whatsapp)\b.{0,40}\b(\+?52\s?\d{2}|\d{2}[\s-]?\d{4}[\s-]?\d{4}|\d{10})\b",
    ],
    "Número equivocado / enganche de conversación": [
        r"\b(numero equivocado|me equivoque de numero|marque mal|disculpa.{0,20}numero equivocado)\b",
    ],
    "Paquete detenido o cobro de aduana": [
        r"\b(no pudimos entregar|intento de entrega|direccion (incompleta|incorrecta|erronea)|paquete detenido)\b",
        r"\b(paquete|envio|pedido)\b.{0,80}\b(pagar|pago|cobro|arancel|costo)\b.{0,60}\b(aduana|liberar|reenvio)\b",
    ],
    "Apoyo, beca o pensión falsa": [
        r"\b(beca|bienestar|pension|apoyo|programa)\b.{0,40}\b(registr\w+|cobr\w+|reclam\w+|deposito)\b.{0,60}\b(enlace|link|aqui|http)\b",
    ],
}

SENALES_DEBILES = {
    "Cuenta o servicio bloqueado con acción urgente", "Amenaza legal, multa o embargo",
    "Pide llamar o escribir a un número desconocido", "Número equivocado / enganche de conversación",
    "Paquete detenido o cobro de aduana", "Apoyo, beca o pensión falsa",
}
SENAL_OFUSCACION = "Texto disfrazado (letras que imitan a otras o caracteres invisibles)"

RE_RIESGO_ALTO = re.compile(
    r"\b(bloquead[oa]s?|suspendid[oa]s?|limitad[oa]s?|cancelad[oa]s?|nip|cvv|contrasena|token|embargo|"
    r"arancel|corte|reclama\w*|reactiva\w*|fraude|clonacion|acceso no autorizado|inicio de sesion|vulnerad[oa])\b"
)
RE_URGENCIA = re.compile(
    r"\b(urgente|inmediat\w+|hoy|24\s?horas|48\s?horas|2\s?horas|verifica|verifique|actualiza|premio|ganaste|"
    r"ganador|adeudo|retenid[oa]|detenid[oa]|reembolso|devolucion|transferencia|deposito|multa|"
    r"cargo\s+no\s+reconocido|ultimo aviso|ultima oportunidad|de lo contrario|vence\w*|expira\w*|regulariza\w*)\b"
)
RE_ADVERTENCIA = re.compile(
    r"\b(no|nunca|jamas)\s+(?:te\s+|le\s+|se\s+)?(?:lo\s+)?"
    r"(compartas|compartir|compartimos|des|reveles|solicitamos|pedimos|pediremos|pedira|solicitara|proporciones)\b"
)
PALABRAS_SENSIBLES = {"nip", "cvv", "token", "contrasena"}

RECOMENDACION = {
    "ALTO_RIESGO": "No abras el enlace, no respondas ni compartas códigos o datos. Si dice ser tu banco o paquetería, entra tú mismo desde su app o sitio oficial. Borra el mensaje y repórtalo.",
    "SOSPECHOSO": "Desconfía. No toques enlaces ni des datos desde este mensaje; verifica directamente con la empresa (app oficial o número impreso en tu tarjeta).",
    "SEGURO": "No se encontraron señales de fraude. Aun así, nunca compartas códigos, NIP o contraseñas por mensaje.",
}
TITULOS = {"ALTO_RIESGO": "Smishing", "SOSPECHOSO": "Probable Smishing", "SEGURO": "No es Smishing"}
RANGOS = {"ALTO_RIESGO": (0.68, 1.0), "SOSPECHOSO": (0.38, 0.67), "SEGURO": (0.0, 0.35)}


# ══════════════════════════════ UTILIDADES BÁSICAS ════════════════════════════
def quitar_acentos(texto: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFD", texto) if unicodedata.category(ch) != "Mn")


def distancia_levenshtein(s1: str, s2: str) -> int:
    if len(s1) < len(s2):
        return distancia_levenshtein(s2, s1)
    if len(s2) == 0:
        return len(s1)
    fila_anterior = range(len(s2) + 1)
    for i, c1 in enumerate(s1):
        fila_actual = [i + 1]
        for j, c2 in enumerate(s2):
            fila_actual.append(min(fila_anterior[j + 1] + 1, fila_actual[j] + 1, fila_anterior[j] + (c1 != c2)))
        fila_anterior = fila_actual
    return fila_anterior[-1]


def host_en_lista(host: str, dominios) -> bool:
    return any(host == d or host.endswith("." + d) for d in dominios)


def es_ipv4(host: str) -> bool:
    m = re.fullmatch(r"(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})", host)
    return bool(m) and all(int(g) <= 255 for g in m.groups())


def dominio_registrable(host: str) -> str:
    partes = host.split(".")
    if len(partes) >= 3 and ".".join(partes[-2:]) in SUFIJOS_COMPUESTOS:
        return ".".join(partes[-3:])
    return ".".join(partes[-2:]) if len(partes) >= 2 else host


def _sufijo_publico(host: str) -> str:
    partes = host.split(".")
    if len(partes) >= 3 and ".".join(partes[-2:]) in SUFIJOS_COMPUESTOS:
        return ".".join(partes[-2:])
    return partes[-1]


# ══════════════════════ LIMPIEZA Y DETECCIÓN DE OFUSCACIÓN ════════════════════
_INVISIBLES = (
    "\u200b\u200c\u200d\u200e\u200f\u202a\u202b\u202c\u202d\u202e\u2060\u2061\u2062\u2063\u2064"
    "\ufeff\u00ad\u180e\u034f\u3164\u2800\ufe0e\ufe0f"
)
_RE_INVISIBLES = re.compile("[" + _INVISIBLES + "\U000e0000-\U000e007f]")
_RE_INVISIBLE_ENTRE_LETRAS = re.compile("(?<=\\w)[" + _INVISIBLES + "](?=\\w)")
_RE_LETRAS_ESPACIADAS = re.compile(r"\b(?:[A-Za-z][\s.\-_*·•|]){2,}[A-Za-z]\b")
_RE_ESQUEMA_ROTO = re.compile(r"\bh(?:tt|xx)p(s?)\s*:\s*/\s*/\s*", re.IGNORECASE)
_RE_DEFANG = re.compile(r"\s*[\[\(\{]\s*(?:\.|dot|punto)\s*[\]\)\}]\s*", re.IGNORECASE)
_RE_WWW_ROTO = re.compile(r"\bwww\s*\.\s*(?=[a-z0-9])", re.IGNORECASE)
_RE_PUNTO_SUELTO = re.compile(
    r"(?<=[A-Za-z0-9])\s+\.(?=(?:com|mx|net|org|info|xyz|top|online|site|club|icu|vip|click|link|shop|store|buzz|lat|live|ly|gle)\b)",
    re.IGNORECASE,
)


def _es_estilizado(ch: str) -> bool:
    o = ord(ch)
    return (
            0xFF10 <= o <= 0xFF19 or 0xFF21 <= o <= 0xFF3A or 0xFF41 <= o <= 0xFF5A
            or 0x1D400 <= o <= 0x1D7FF or 0x24B6 <= o <= 0x24E9 or 0x1F130 <= o <= 0x1F189
    )


def analizar_ofuscacion(texto: str) -> dict:
    vacio = {"homoglifos": 0, "estilizados": 0, "invisibles": 0, "mezcla_scripts": 0,
             "en_url": False, "texto_ofuscado": False}
    if not texto:
        return vacio
    latinas = sum(1 for ch in texto if ch.isascii() and ch.isalpha())
    homo = est = mezcla = 0
    en_url = False
    for tok in texto.split():
        t_homo = sum(1 for ch in tok if ch in HOMOGLIFOS)
        t_est = sum(1 for ch in tok if _es_estilizado(ch))
        homo += t_homo
        est += t_est
        if t_homo and any(ch.isascii() and ch.isalpha() for ch in tok):
            mezcla += 1
        if (t_homo or t_est) and ("://" in tok or re.search(r"\w\.\w", tok)):
            en_url = True
    invis = len(_RE_INVISIBLE_ENTRE_LETRAS.findall(texto))
    if latinas < 3:
        homo = mezcla = 0
        en_url = en_url and est > 0
    return {
        "homoglifos": homo, "estilizados": est, "invisibles": invis, "mezcla_scripts": mezcla,
        "en_url": en_url, "texto_ofuscado": homo > 0 or est >= 3 or invis >= 2,
    }


def reparar_urls(texto: str) -> str:
    texto = _RE_ESQUEMA_ROTO.sub(lambda m: "http" + m.group(1) + "://", texto)
    texto = _RE_DEFANG.sub(".", texto)
    texto = _RE_WWW_ROTO.sub("www.", texto)
    texto = _RE_PUNTO_SUELTO.sub(".", texto)
    return texto


def limpiar_entrada(texto: str) -> str:
    if not texto:
        return ""
    texto = unicodedata.normalize("NFKC", texto)
    texto = _RE_INVISIBLES.sub("", texto)
    texto = "".join(HOMOGLIFOS.get(ch, ch) for ch in texto)
    texto = texto.replace("。", ".").replace("｡", ".")
    texto = _RE_LETRAS_ESPACIADAS.sub(lambda m: re.sub(r"[\s.\-_*·•|]", "", m.group(0)), texto)
    return reparar_urls(texto)


# ══════════════════════════ EXTRACCIÓN DE URLS / CORREOS ══════════════════════
_TLD_ALT = "|".join(re.escape(t) for t in TLDS_URL)
PATRON_URL = re.compile(
    r"(?:https?://[^\s<>\"']+"
    r"|www\.[^\s<>\"']+"
    r"|(?<![\w@.\-])(?:\d{1,3}\.){3}\d{1,3}(?::\d{1,5})?(?:/[^\s<>\"']*)?(?!\d)"
    r"|(?<![\w@.\-])(?:[a-z0-9](?:[a-z0-9\-]{0,61}[a-z0-9])?\.)+(?:" + _TLD_ALT + r")(?![a-z0-9\-])"
                                                                                  r"(?::\d{1,5})?(?:/[^\s<>\"']*)?)",
    re.IGNORECASE,
    )
_PUNTUACION_FINAL = ".,;:!?)]}\"'>"
RE_CORREO = re.compile(r"[a-z0-9._%+\-]+@((?:[a-z0-9\-]+\.)+[a-z]{2,})", re.IGNORECASE)


def _url_valida(url: str) -> bool:
    if len(url) < 4:
        return False
    bajo = url.lower()
    if bajo.startswith(("http://", "https://")):
        return len(url) > 8
    if bajo.startswith("www."):
        return len(url) > 5
    host = re.split(r"[/:]", url, 1)[0]
    if es_ipv4(host):
        return True
    if re.fullmatch(r"(?:\d{1,3}\.){3}\d{1,3}", host):
        return False
    sin_ruta = "/" not in url
    ultimo = host.rsplit(".", 1)[-1]
    if sin_ruta and len(ultimo) > 1 and ultimo.istitle():
        return False
    return True


def _iterar_urls(texto: str):
    for m in PATRON_URL.finditer(texto):
        url = m.group(0).rstrip(_PUNTUACION_FINAL)
        if _url_valida(url):
            yield m.start(), url


def extraer_urls(texto: str) -> list:
    return list(dict.fromkeys(u for _, u in _iterar_urls(texto)))


def reemplazar_urls(texto: str, funcion) -> str:
    partes, pos = [], 0
    for ini, url in _iterar_urls(texto):
        if ini < pos:
            continue
        partes.append(texto[pos:ini])
        partes.append(funcion(url))
        pos = ini + len(url)
    partes.append(texto[pos:])
    return "".join(partes)


def extraer_correos(texto: str) -> list:
    sin_urls = reemplazar_urls(texto, lambda _u: " ")
    return list(dict.fromkeys(m.group(1).lower() for m in RE_CORREO.finditer(sin_urls)))


# ════════════════════════════ ANÁLISIS ESTRUCTURAL DE URL ═════════════════════
def tiene_redireccion_abierta(host: str, ruta: str, query: str) -> bool:
    try:
        params = parse_qs(query, keep_blank_values=True)
    except Exception:
        params = {}
    for clave, valores in params.items():
        if clave.lower() in REDIRECT_PARAMS:
            for v in valores:
                v = unquote(v).lower()
                if v.startswith(("http", "//", "www.")) or re.search(r"\.[a-z]{2,}(?:/|$)", v):
                    return True
    resto = unquote(ruta + "?" + query).lower()
    return bool(re.search(r"https?://", resto))


def descomponer_url(crudo: str):
    raw = (crudo or "").strip().strip("<>\"'").rstrip(_PUNTUACION_FINAL)
    if not raw:
        return None
    if not re.match(r"^[a-z][a-z0-9+.\-]*://", raw, re.IGNORECASE):
        raw = "http://" + raw
    try:
        p = urlparse(raw)
        host_crudo = (p.hostname or "").lower()
    except ValueError:
        return {"error": True, "host": "", "ruta": "", "query": "", "esquema": "", "puerto": None,
                "puerto_invalido": False, "usuario": False, "es_ip": False, "punycode": False,
                "redireccion": False, "url_norm": raw, "host_unicode": ""}
    puerto, puerto_invalido = None, False
    try:
        puerto = p.port
    except ValueError:
        puerto_invalido = True
    host = host_crudo.rstrip(".")
    if host.startswith("www."):
        host = host[4:]
    host_unicode = host
    punycode = "xn--" in host
    if punycode:
        try:
            host_unicode = host.encode("ascii").decode("idna")
        except Exception:
            pass
    es_ip = es_ipv4(host) or ":" in host or bool(re.fullmatch(r"\d{8,10}|0x[0-9a-f]{6,8}", host))
    ruta, query = (p.path or "").lower(), (p.query or "").lower()
    return {
        "error": False, "host": host, "host_unicode": host_unicode, "ruta": ruta, "query": query,
        "esquema": p.scheme.lower(), "puerto": puerto, "puerto_invalido": puerto_invalido,
        "usuario": p.username is not None or "@" in (p.netloc or ""), "es_ip": es_ip,
        "punycode": punycode, "redireccion": tiene_redireccion_abierta(host, ruta, query),
        "url_norm": raw,
    }


def entidad_oficial(host: str):
    for entidad, dominios in DOMINIOS_OFICIALES.items():
        if host_en_lista(host, dominios):
            return entidad
    return None


def clasificar_dominio(host: str, ruta: str = "", query: str = ""):
    if not host:
        return "externa", None
    if es_ipv4(host) or ":" in host or re.fullmatch(r"\d{8,10}|0x[0-9a-f]{6,8}", host):
        return "ip", None
    if host_en_lista(host, HOSTS_NO_CONFIABLES) or (host == "docs.google.com" and "forms" in ruta):
        return "formulario", None
    if host_en_lista(host, ACORTADORES):
        return "acortador", None
    if host_en_lista(host, MENSAJERIA):
        return "mensajeria", None
    if host_en_lista(host, HOSTING_ABUSABLE):
        return "hosting", None
    ent = entidad_oficial(host)
    if ent:
        return "oficial", ent
    if host_en_lista(host, DOMINIOS_CONOCIDOS):
        return "conocida", None
    return "externa", None


# ══════════════════════════ SUPLANTACIÓN DE MARCA EN DOMINIO ══════════════════
_LEET_L = str.maketrans({"0": "o", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s", "1": "l"})
_LEET_I = str.maketrans({"0": "o", "3": "e", "4": "a", "5": "s", "7": "t", "@": "a", "$": "s", "1": "i"})


def _variantes_token(token: str):
    sin_digitos = token.strip("0123456789")
    vistos = []
    for v in (token, token.translate(_LEET_L), token.translate(_LEET_I), sin_digitos):
        if v and v not in vistos:
            vistos.append(v)
    return vistos


def _token_contiene_marca(token: str, marca: str) -> bool:
    for t in _variantes_token(token):
        if t == marca:
            return True
        if len(marca) >= 7 and marca in t:
            return True
        if t.startswith(marca) and t[len(marca):] in PALABRAS_ANZUELO:
            return True
        if t.endswith(marca) and t[: -len(marca)] in PALABRAS_ANZUELO:
            return True
    return False


def _etiquetas_de_marca(host: str):
    partes = host.split(".")
    n_sufijo = 2 if _sufijo_publico(host).count(".") else 1
    cuerpo = partes[:-n_sufijo] if len(partes) > n_sufijo else partes[:1]
    tokens = []
    for etiqueta in cuerpo:
        tokens.extend(t for t in re.split(r"[-_]+", etiqueta) if t)
        tokens.append(etiqueta)
    return list(dict.fromkeys(tokens))


def detectar_suplantacion_host(host: str):
    if not host or es_ipv4(host):
        return None

    envuelto = "." + host + "."
    for entidad, dominios in DOMINIOS_OFICIALES.items():
        for d in dominios:
            if ("." + d + ".") in envuelto and not host_en_lista(host, [d]):
                return {"tipo": "oficial_incrustado", "entidad": entidad, "fuerte": True,
                        "detalle": f"El dominio oficial '{d}' aparece escondido como subdominio de '{host}'"}

    tokens = _etiquetas_de_marca(host)
    for entidad, marcas in MARCAS_HOST.items():
        for marca in marcas:
            if any(_token_contiene_marca(t, marca) for t in tokens):
                return {"tipo": "marca_en_dominio", "entidad": entidad, "fuerte": True,
                        "detalle": f"El dominio '{host}' usa el nombre de {entidad} sin ser oficial"}

    raiz = dominio_registrable(host).split(".")[0]
    candidatos = {raiz} | {t for t in re.split(r"[-_]+", raiz) if len(t) >= 4}
    for cand in candidatos:
        if len(cand) < 4:
            continue
        variantes = {cand, cand.replace("rn", "m"), cand.replace("vv", "w"),
                     cand.translate(_LEET_L), cand.translate(_LEET_I)}
        for entidad, dominios in DOMINIOS_OFICIALES.items():
            for d in dominios:
                raiz_of = d.split(".")[0]
                if cand == raiz_of:
                    continue
                corta = raiz_of in ("bbva", "hsbc")
                if len(raiz_of) < 5 and not corta:
                    continue
                for v in variantes:
                    dist = distancia_levenshtein(v, raiz_of)
                    umbral = 2 if len(raiz_of) >= 8 else 1
                    if dist <= umbral:
                        det = (f"'{host}' usa letras parecidas para imitar a '{d}'"
                               if dist == 0 else f"'{host}' imita a '{d}' (cambia {dist} letra(s))")
                        return {"tipo": "typosquatting", "entidad": entidad,
                                "fuerte": len(raiz_of) >= 7 or corta, "detalle": det}
    return None


def tiene_tld_sospechoso(host: str) -> bool:
    return any(host.endswith(t) for t in TLDS_SOSPECHOSOS)


# ══════════════════════ TOKEN SEMÁNTICO DE URL PARA EL MODELO ═════════════════
_TOKEN_POR_CATEGORIA = {
    "oficial": "url_oficial_token", "conocida": "url_conocida_token",
    "acortador": "enlace_corto_token", "formulario": "enlace_corto_token",
    "mensajeria": "enlace_corto_token", "hosting": "enlace_hosting_token", "ip": "url_ip_token",
}


def token_url(url: str) -> str:
    d = descomponer_url(url)
    if not d or d["error"] or not d["host"]:
        return " url_sospechosa_token "
    cat, _ = clasificar_dominio(d["host"], d["ruta"], d["query"])
    tokens = [_TOKEN_POR_CATEGORIA.get(cat, "url_sospechosa_token")]
    if cat in ("externa", "hosting", "ip"):
        if detectar_suplantacion_host(d["host"]):
            tokens.append("url_marca_falsa_token")
        if tiene_tld_sospechoso(d["host"]):
            tokens.append("tld_riesgo_token")
    if d["redireccion"]:
        tokens.append("url_redireccion_token")
    if d["usuario"]:
        tokens.append("url_arroba_token")
    return " " + " ".join(tokens) + " "


# ══════════════════════════════════ NORMALIZACIÓN ═════════════════════════════
_RE_HORA = re.compile(r"\b\d{1,2}:\d{2}\s*(?:a\.?\s*m\.?|p\.?\s*m\.?)?(?!\d)")
_RE_TEL = re.compile(r"\b(?:\+?52)?\s?\d{2,3}[\s-]?\d{3,4}[\s-]?\d{4}\b")
_RE_MONTO = re.compile(r"\$\s?\d+(?:[.,]\d+)*")
_RE_NUM_LARGO = re.compile(r"\b\d{4,8}\b")


def normalizar_texto(texto: str) -> str:
    """Texto crudo → texto normalizado para TF-IDF. Compartido con entrenar.py."""
    if not texto:
        return ""
    ofuscacion = analizar_ofuscacion(texto)
    t = limpiar_entrada(texto)
    t = reemplazar_urls(t, token_url)
    t = quitar_acentos(t.lower())
    t = re.sub(r"mensajes? de texto con [\d\s+()\-]+\(?sms/mms\)?", " ", t)
    t = _RE_HORA.sub(" ", t)
    t = _RE_TEL.sub(" tel_token ", t)
    t = _RE_MONTO.sub(" monto_token ", t)
    t = _RE_NUM_LARGO.sub(" num_token ", t)
    t = re.sub(r"[^a-z0-9_\s]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    if ofuscacion["texto_ofuscado"]:
        t = (t + " ofuscado_token").strip()
    return t


# ═══════════════════════════════ LIMPIEZA DE CAPTURAS (OCR) ═══════════════════
_RUIDO_UI = re.compile(
    r"(?:escribe un mensaje|mensajes? de texto(?: con .*)?|sms/mms|sms|mms|hoy|ayer|ahora|en linea|"
    r"escribiendo\.*|entregado|leido|visto|enviado|\d{1,3}\s?%|"
    r"(?:hoy|ayer|lun|mar|mie|jue|vie|sab|dom)[a-z]*\.?,?\s*\d{1,2}:\d{2}.*|"
    r"\d{1,2}:\d{2}\s*(?:a\.?\s?m\.?|p\.?\s?m\.?)?|\d{1,2}\s+de\s+[a-z]+(?:\s+de\s+\d{4})?|"
    r"[<>‹›«»\W]+|5g|4g|lte|wi-?fi)"
)
_OPERADOR = re.compile(r"(?:telcel|at&t|movistar|bait|unefon|virgin mobile|weex|altan)(?:\s*(?:5g|4g|lte|wi-?fi))?")
_HORA_O_BATERIA = re.compile(r"\d{1,2}:\d{2}|\d{1,3}\s?%")
_URL_CARACTERES = re.compile(r"[A-Za-z0-9\-._~:/?#\[\]@!$&'()*+,;=%]+")
_TLD_SET = set(TLDS_URL)


def _url_incompleta(linea: str) -> bool:
    partes = linea.split()
    if not partes:
        return False
    tok = partes[-1]
    if not re.match(r"(?i)(https?://|www\.)", tok):
        return False
    if tok[-1] in "-/=._&?%#":
        return True
    d = descomponer_url(tok)
    if not d or not d["host"] or "." not in d["host"]:
        return True
    return not any(d["host"].endswith("." + t) or d["host"] == t for t in _TLD_SET)


def limpiar_ruido_ocr(texto_ocr: str) -> str:
    if not texto_ocr:
        return ""
    lineas = [l.strip() for l in texto_ocr.replace("\r", "\n").splitlines() if l.strip()]
    barra_estado = any(_HORA_O_BATERIA.search(l) for l in lineas[:4])
    utiles = []
    for i, l in enumerate(lineas):
        plano = quitar_acentos(l).lower()
        if _RUIDO_UI.fullmatch(plano):
            continue
        if barra_estado and i < 4 and len(plano) <= 14 and _OPERADOR.fullmatch(plano):
            continue
        if len(l) == 1 and not l.isalnum():
            continue
        utiles.append(l)
    salida = []
    for l in utiles:
        if salida and _url_incompleta(salida[-1]):
            primera, _, resto = l.partition(" ")
            if _URL_CARACTERES.fullmatch(primera):
                salida[-1] += primera
                if resto:
                    salida.append(resto)
                continue
        salida.append(l)
    return " ".join(salida)


# ══════════════════════════════════ UTILIDADES DE TEXTO ═══════════════════════
_RE_TEL_EXT = re.compile(r"(?<![\d\w])\+?(?:52)?[\s.-]?\(?\d{2,3}\)?[\s.-]?\d{3,4}[\s.-]?\d{4}(?!\d)")


def extraer_telefonos(texto: str) -> list:
    sin_urls = reemplazar_urls(texto, lambda _u: " ")
    encontrados = []
    for m in _RE_TEL_EXT.finditer(sin_urls):
        digitos = re.sub(r"\D", "", m.group(0))
        if 10 <= len(digitos) <= 13:
            encontrados.append(m.group(0).strip())
    return list(dict.fromkeys(encontrados))


def detectar_entidades(texto_sin_acentos: str) -> list:
    encontradas = []
    for entidad, patrones in ENTIDADES_KEYWORDS.items():
        if any(re.search(p, texto_sin_acentos, re.IGNORECASE) for p in patrones):
            encontradas.append(entidad)
    for entidad, patrones in ENTIDADES_MAYUSCULAS.items():
        if entidad not in encontradas and any(re.search(p, texto_sin_acentos) for p in patrones):
            encontradas.append(entidad)
    return encontradas


def _entidad_desde_archivo(stem: str) -> str:
    plano = re.sub(r"[^a-z0-9]", "", stem.lower())
    for entidad in DOMINIOS_OFICIALES:
        n = re.sub(r"[^a-z0-9]", "", entidad.lower())
        if plano and (plano in n or n in plano):
            return entidad
    return stem.upper()


# ════════════════════════════════════ EL MOTOR ════════════════════════════════
class MotorSmishingHibrido:
    def __init__(self, assets_dir: str, db_dir: str = None):
        self.assets_dir = assets_dir
        self.db_dir = db_dir or assets_dir
        self.advertencias = []
        self.ml_confiable = True
        self._cargar_o_entrenar_modelo()
        self._inicializar_bd()
        self._logos = None
        if cv2 is not None:
            self.orb = cv2.ORB_create(nfeatures=600)
            self.bf = cv2.BFMatcher(cv2.NORM_HAMMING)
        else:
            self.orb = self.bf = None

    def _cargar_o_entrenar_modelo(self):
        ruta_modelo = os.path.join(self.assets_dir, "smishing_model.pkl")
        ruta_vec = os.path.join(self.assets_dir, "tfidf_vectorizer.pkl")
        try:
            self.modelo = joblib.load(ruta_modelo)
            vec = joblib.load(ruta_vec)
            if isinstance(vec, dict):
                self.vec_palabras, self.vec_chars = vec["palabras"], vec["chars"]
                version = vec.get("version_norm")
            else:
                self.vec_palabras, self.vec_chars, version = vec, None, None
            if version != VERSION_NORMALIZACION:
                self.ml_confiable = False
                self.advertencias.append(
                    "El modelo fue entrenado con otra versión de normalización: vuelve a ejecutar "
                    "entrenar.py. Mientras tanto el veredicto usa solo reglas."
                )
        except Exception:
            self._entrenar_con_semillas()

    def _entrenar_con_semillas(self):
        semillas = [
            ("bbva su cuenta ha sido bloqueada por actividad sospechosa verifique aqui http://bbva-alerta.xyz", 2),
            ("banamex alerta cargo no reconocido cancelalo de inmediato en http://banamex-seguro.top", 2),
            ("santander tu token digital vencera hoy actualiza tus datos en http://santander-token.info", 2),
            ("sat mexico saldo a favor pendiente de devolucion ingrese su rfc en http://sat-devolucion.xyz", 2),
            ("cfe aviso su servicio sera cortado por adeudo realice su pago en http://cfe-pago.online", 2),
            ("dhl su envio esta retenido en aduana pague arancel en http://dhl-aduana.shop", 2),
            ("whatsapp soporte detectamos inicio de sesion envia el codigo de 6 digitos", 2),
            ("hola mama se me cayo el celular me puedes hacer una transferencia urgente", 1),
            ("oferta de trabajo desde casa ganando diarios dando likes escribenos https://bit.ly/trabajo1", 1),
            ("credito preaprobado inmediato sin buro solicitalo hoy mismo https://bit.ly/cred1", 1),
            ("https://bbva.com", 0), ("https://www.bbva.mx", 0),
            ("hola nos vemos manana a las 10 am en la biblioteca para revisar la tesis", 0),
            ("tu codigo de verificacion de whatsapp es 482910 no compartas este codigo con nadie", 0),
            ("bbva compra aprobada por 320 mxn con tarjeta terminacion 4512", 0),
            ("dhl tu envio sera entregado hoy rastrea en https://www.dhl.com/mx-es/home/rastreo.html", 0),
            ("amazon tu paquete se entregara hoy revisa los detalles en https://www.amazon.com.mx", 0),
        ]
        textos = [normalizar_texto(t) for t, _ in semillas]
        y = [c for _, c in semillas]
        self.vec_palabras = TfidfVectorizer(ngram_range=(1, 2), max_features=8000, sublinear_tf=True)
        self.vec_chars = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), max_features=8000, sublinear_tf=True)
        x = hstack([self.vec_palabras.fit_transform(textos), self.vec_chars.fit_transform(textos)])
        self.modelo = LogisticRegression(C=3.5, max_iter=1500, class_weight="balanced")
        self.modelo.fit(x, y)
        self.advertencias.append("No se encontraron .pkl: se usa un modelo mínimo de emergencia.")

    def predecir_probs(self, texto: str) -> dict:
        if not self.ml_confiable:
            return {"p0": 1.0, "p1": 0.0, "p2": 0.0}
        limpio = normalizar_texto(texto)
        if not limpio:
            return {"p0": 1.0, "p1": 0.0, "p2": 0.0}
        partes = [self.vec_palabras.transform([limpio])]
        if self.vec_chars is not None:
            partes.append(self.vec_chars.transform([limpio]))
        vec = hstack(partes) if len(partes) > 1 else partes[0]
        probs = self.modelo.predict_proba(vec)[0]
        por_clase = {int(c): float(p) for c, p in zip(self.modelo.classes_, probs)}
        return {"p0": por_clase.get(0, 0.0), "p1": por_clase.get(1, 0.0), "p2": por_clase.get(2, 0.0)}

    def _inicializar_bd(self):
        self.indicadores = {"dominio": {}, "telefono": {}}
        rutas = [os.path.join(self.db_dir, "smishing_db.sqlite"),
                 os.path.join(tempfile.gettempdir(), "smishing_db.sqlite"), ":memory:"]
        self._conn = None
        for ruta in rutas:
            try:
                conn = sqlite3.connect(ruta, check_same_thread=False)
                conn.execute("CREATE TABLE IF NOT EXISTS indicadores_fraude (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                             "tipo TEXT, valor TEXT UNIQUE, entidad_suplantada TEXT)")
                conn.execute("CREATE TABLE IF NOT EXISTS retroalimentacion (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                             "texto TEXT, etiqueta_usuario INTEGER, fecha TEXT)")
                conn.commit()
                self._conn, self.db_path = conn, ruta
                break
            except sqlite3.Error:
                continue
        semillas = [
            ("dominio", "bbva-seguridad-mx.com", "BBVA"), ("dominio", "santander-verificacion.net", "Santander"),
            ("dominio", "cfe-pagos-linea.com", "CFE"), ("dominio", "estafeta-rastreo-mx.info", "Estafeta"),
            ("dominio", "banorte-acceso.xyz", "Banorte"), ("dominio", "hsbc-aclaraciones.net", "HSBC"),
            ("dominio", "dhl-rastreo-mx.info", "DHL"), ("dominio", "correos-mx-pago.com", "Correos de México"),
        ]
        if self._conn is not None:
            self._conn.executemany("INSERT OR IGNORE INTO indicadores_fraude (tipo, valor, entidad_suplantada) VALUES (?, ?, ?)", semillas)
            self._conn.commit()
            filas = self._conn.execute("SELECT tipo, valor, entidad_suplantada FROM indicadores_fraude").fetchall()
        else:
            filas = semillas
        for tipo, valor, entidad in filas:
            self.indicadores.setdefault(tipo, {})[valor] = entidad

    @staticmethod
    def _normalizar_indicador(tipo: str, valor: str):
        if tipo == "telefono":
            d = re.sub(r"\D", "", valor)
            return d[-10:] if len(d) >= 10 else None
        info = descomponer_url(valor)
        return info["host"] if info and info["host"] else None

    def registrar_indicador(self, tipo: str, valor: str, entidad: str = "") -> bool:
        valor_n = self._normalizar_indicador(tipo, valor)
        if not valor_n or tipo not in ("dominio", "telefono"):
            return False
        if self._conn is not None:
            self._conn.execute("INSERT OR IGNORE INTO indicadores_fraude (tipo, valor, entidad_suplantada) VALUES (?, ?, ?)",
                               (tipo, valor_n, entidad))
            self._conn.commit()
        self.indicadores[tipo][valor_n] = entidad
        return True

    def registrar_retroalimentacion(self, texto: str, etiqueta_usuario: int) -> bool:
        if self._conn is None or etiqueta_usuario not in (0, 1, 2) or not texto.strip():
            return False
        self._conn.execute("INSERT INTO retroalimentacion (texto, etiqueta_usuario, fecha) VALUES (?, ?, ?)",
                           (texto, int(etiqueta_usuario), datetime.now().isoformat(timespec="seconds")))
        self._conn.commit()
        return True

    def exportar_retroalimentacion_csv(self, ruta_csv: str) -> int:
        if self._conn is None:
            return 0
        filas = self._conn.execute("SELECT texto, etiqueta_usuario FROM retroalimentacion").fetchall()
        with open(ruta_csv, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["mensaje", "etiqueta"])
            w.writerows(filas)
        return len(filas)

    def verificar_base_datos(self, urls: list, telefonos: list) -> dict:
        coincidencias = []
        for u in urls:
            d = descomponer_url(u)
            if not d or not d["host"]:
                continue
            for valor, entidad in self.indicadores["dominio"].items():
                if d["host"] == valor or d["host"].endswith("." + valor):
                    coincidencias.append({"indicador": valor, "entidad": entidad})
        for tel in telefonos:
            limpio = re.sub(r"\D", "", tel)[-10:]
            if limpio in self.indicadores["telefono"]:
                coincidencias.append({"indicador": limpio, "entidad": self.indicadores["telefono"][limpio]})
        return {"reportado_en_bd": bool(coincidencias), "coincidencias": coincidencias}

    def analizar_url_paso_a_paso(self, url_cruda: str, entidades_mencionadas: list, host_ofuscado: bool = False) -> dict:
        base = {"url": url_cruda}
        d = descomponer_url(url_cruda)
        if d is None or d["error"] or not d["host"]:
            return {**base, "categoria": "sospechosa", "riesgo": 0.70, "hallazgos": ["URL malformada o sin dominio válido"]}
        host, ruta, query = d["host"], d["ruta"], d["query"]
        categoria_base, entidad = clasificar_dominio(host, ruta, query)
        marco = {**base, "host": host}

        if d["esquema"] not in ("http", "https"):
            return {**marco, "categoria": "sospechosa", "suplantacion": None, "riesgo": 0.85,
                    "hallazgos": [f"Esquema no web ('{d['esquema']}://')"]}

        if host_ofuscado:
            return {**marco, "categoria": "sospechosa", "riesgo": 0.98,
                    "suplantacion": f"Dominio disfrazado con caracteres parecidos para imitar '{host}'",
                    "hallazgos": [f"El enlace usa letras de otro alfabeto o de adorno para imitar '{host}'"]}

        if categoria_base == "oficial":
            if d["redireccion"]:
                return {**marco, "categoria": "sospechosa", "suplantacion": None, "riesgo": 0.80,
                        "hallazgos": [f"Dominio oficial de {entidad}, pero la URL redirige a OTRO sitio"]}
            return {**marco, "categoria": "oficial", "entidad": entidad, "riesgo": 0.0,
                    "hallazgos": [f"Dominio oficial verificado de {entidad}"]}
        if categoria_base == "conocida":
            if d["redireccion"]:
                return {**marco, "categoria": "sospechosa", "suplantacion": None, "riesgo": 0.65,
                        "hallazgos": ["Sitio conocido usado como redirector hacia otro enlace"]}
            return {**marco, "categoria": "conocida", "entidad": None, "riesgo": 0.02,
                    "hallazgos": ["Dominio público conocido"]}
        if categoria_base in ("acortador", "formulario"):
            riesgo = 0.60 if entidades_mencionadas else 0.50
            extra = [f"Menciona {', '.join(entidades_mencionadas)} pero oculta el destino real"] if entidades_mencionadas else []
            return {**marco, "categoria": "acortador", "entidad": None, "riesgo": riesgo,
                    "hallazgos": ["Enlace acortado o formulario abierto (oculta el destino real)"] + extra}
        if categoria_base == "mensajeria":
            return {**marco, "categoria": "mensajeria", "entidad": None, "riesgo": 0.30,
                    "hallazgos": ["Redirección directa a chat de mensajería"]}

        hallazgos, suplantaciones = [], []
        riesgo = {"externa": 0.35, "hosting": 0.55, "ip": 0.85}[categoria_base]
        if categoria_base == "hosting":
            hallazgos.append(f"Página alojada en una plataforma gratuita ('{host}'), no en un sitio oficial")
        if categoria_base == "ip":
            hallazgos.append("Usa una dirección IP numérica en lugar de un nombre de dominio")
        if d["usuario"]:
            riesgo = max(riesgo, 0.95)
            hallazgos.append("Usa '@' en la URL para ocultar el dominio real")
        if d["puerto_invalido"] or (d["puerto"] and d["puerto"] not in (80, 443)):
            riesgo = max(riesgo, 0.80)
            hallazgos.append(f"Usa un puerto inusual ({d['puerto'] if d['puerto'] else 'inválido'})")
        if d["punycode"]:
            riesgo = max(riesgo, 0.85)
            hallazgos.append(f"Dominio con caracteres internacionales (xn--): se ve como '{d['host_unicode']}'")
        if d["redireccion"]:
            riesgo = max(riesgo, 0.70)
            hallazgos.append("La URL lleva dentro otro enlace (redirección)")

        for ent in entidades_mencionadas:
            reales = ", ".join(DOMINIOS_OFICIALES.get(ent, []))
            suplantaciones.append(f"Suplantación de {ent}: '{host}' (oficial: {reales})")
            riesgo = 0.96
        sup = detectar_suplantacion_host(host)
        if sup:
            if sup["fuerte"]:
                riesgo = max(riesgo, 0.96)
                reales = ", ".join(DOMINIOS_OFICIALES.get(sup["entidad"], []))
                if sup["entidad"] in entidades_mencionadas:
                    suplantaciones[:] = [x for x in suplantaciones if not x.startswith(f"Suplantación de {sup['entidad']}:")]
                suplantaciones.append(f"{sup['detalle']} (oficial: {reales})")
            else:
                riesgo = max(riesgo, 0.70)
                hallazgos.append(f"Posible imitación de {sup['entidad']}: {sup['detalle']}")
        hallazgos = suplantaciones + hallazgos

        if tiene_tld_sospechoso(host):
            riesgo = max(riesgo, 0.75)
            hallazgos.append("Extensión de dominio (TLD) frecuentemente usada en fraude")
        if host.count("-") >= 2:
            riesgo = max(riesgo, 0.75)
            hallazgos.append("Dominio con múltiples guiones")
        if host.count(".") >= 4:
            riesgo = max(riesgo, 0.60)
            hallazgos.append("Demasiados subdominios encadenados")
        if len(host) > 45:
            riesgo = max(riesgo, 0.60)
            hallazgos.append("Dominio inusualmente largo")
        if any(k in f"{ruta}?{query}" for k in RUTAS_SOSPECHOSAS):
            riesgo = min(1.0, riesgo + 0.15)
            hallazgos.append("La ruta del enlace pide verificación, pago o credenciales")
        if d["esquema"] == "http":
            riesgo = min(1.0, riesgo + 0.10)
            hallazgos.append("Conexión sin cifrado HTTPS")
        return {**marco, "categoria": "sospechosa", "suplantacion": suplantaciones[0] if suplantaciones else None,
                "suplantaciones": suplantaciones, "riesgo": round(riesgo, 2),
                "hallazgos": hallazgos or ["Dominio externo no reconocido"]}

    def analizar_texto_y_urls(self, texto: str, hosts_ofuscados=frozenset(), ofuscacion=None) -> dict:
        t = quitar_acentos(texto)
        urls = extraer_urls(t)
        correos = extraer_correos(t)
        telefonos = extraer_telefonos(t)
        entidades = detectar_entidades(t)
        minusculas = t.lower()

        riesgo_alto = [w.lower() for w in RE_RIESGO_ALTO.findall(minusculas)]
        urgencia = [w.lower() for w in RE_URGENCIA.findall(minusculas)]
        hay_advertencia = bool(RE_ADVERTENCIA.search(minusculas))

        cat = {"oficial": [], "conocida": [], "sospechosa": [], "acortador": [], "mensajeria": []}
        suplantaciones, detalle_urls, redirecciones, entidades_enlace = [], [], [], set()
        riesgo_url = 0.0
        for u in urls:
            info = descomponer_url(u)
            host = info["host"] if info else ""
            a = self.analizar_url_paso_a_paso(u, entidades, host_ofuscado=host in hosts_ofuscados)
            detalle_urls.append(a)
            riesgo_url = max(riesgo_url, a["riesgo"])
            c = a["categoria"]
            if c == "oficial":
                cat["oficial"].append(f"{a['host']} ({a['entidad']})")
                entidades_enlace.add(a["entidad"])
            elif c == "conocida":
                cat["conocida"].append(a["host"])
            elif c in ("acortador", "mensajeria"):
                cat[c].append(u)
            else:
                cat["sospechosa"].append(u)
                suplantaciones.extend(a.get("suplantaciones") or ([a["suplantacion"]] if a.get("suplantacion") else []))
            if info and info["redireccion"]:
                redirecciones.append(u)

        correo_gratuito_con_marca = False
        for dom in correos:
            if dom in CORREOS_GRATUITOS:
                correo_gratuito_con_marca = correo_gratuito_con_marca or bool(entidades)
                continue
            if clasificar_dominio(dom)[0] == "oficial":
                continue
            sup = detectar_suplantacion_host(dom)
            if sup and sup["fuerte"]:
                suplantaciones.append(f"Correo con dominio falso: {sup['detalle']}")
                riesgo_url = max(riesgo_url, 0.90)

        if hay_advertencia and not cat["sospechosa"]:
            riesgo_alto = [w for w in riesgo_alto if w not in PALABRAS_SENSIBLES]

        puntaje_texto = 0.0
        if riesgo_alto:
            puntaje_texto += min(0.55, 0.25 * len(set(riesgo_alto)))
        if urgencia:
            puntaje_texto += min(0.45, 0.15 * len(set(urgencia)))
        if ofuscacion and ofuscacion.get("texto_ofuscado"):
            puntaje_texto += 0.30

        sin_enlaces_dudosos = urls and not (cat["sospechosa"] or cat["acortador"] or cat["mensajeria"])
        if sin_enlaces_dudosos:
            score_regex = min(0.45, 0.50 * puntaje_texto)
        else:
            score_regex = min(1.0, max(riesgo_url, 0.65 * riesgo_url + 0.45 * puntaje_texto))

        return {
            "urls": urls, "detalle_urls": detalle_urls,
            "enlaces_oficiales": list(dict.fromkeys(cat["oficial"])),
            "enlaces_conocidos": list(dict.fromkeys(cat["conocida"])),
            "enlaces_mensajeria": cat["mensajeria"],
            "enlaces_sospechosos": list(dict.fromkeys(cat["sospechosa"])),
            "suplantaciones": list(dict.fromkeys(suplantaciones)),
            "acortadores": cat["acortador"],
            "redirecciones": redirecciones,
            "entidades_enlaces_oficiales": sorted(entidades_enlace),
            "entidades_mencionadas": entidades,
            "correos": correos, "correo_gratuito_con_marca": correo_gratuito_con_marca,
            "telefonos": telefonos,
            "palabras_gatillo": list(dict.fromkeys(riesgo_alto + urgencia)),
            "score_regex": round(score_regex, 3),
        }

    def detectar_senales_sociales(self, texto: str, ofuscacion=None) -> list:
        t = re.sub(r"\s+", " ", quitar_acentos(texto.lower()))
        senales = [n for n, pats in PATRONES_SOCIALES.items() if any(re.search(p, t) for p in pats)]
        if ofuscacion and ofuscacion.get("texto_ofuscado"):
            senales.append(SENAL_OFUSCACION)
        return senales

    def preprocesar_imagen(self, ruta_imagen: str):
        img = cv2.imread(ruta_imagen)
        if img is None:
            raise ValueError("No se pudo cargar la captura de pantalla.")
        gris = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        para_ocr = cv2.bitwise_not(gris) if gris.mean() < 110 else gris
        factor = 2.0 if min(para_ocr.shape) < 900 else 1.0
        ampliada = cv2.resize(para_ocr, None, fx=factor, fy=factor, interpolation=cv2.INTER_CUBIC) if factor != 1.0 else para_ocr
        mejorada = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(ampliada)
        suave = cv2.GaussianBlur(mejorada, (3, 3), 0)
        binarizada = cv2.adaptiveThreshold(suave, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 10)
        return gris, binarizada

    def leer_qr(self, ruta_imagen: str) -> list:
        if cv2 is None:
            return []
        img = cv2.imread(ruta_imagen)
        if img is None:
            return []
        detector = cv2.QRCodeDetector()
        encontrados = []
        variantes = [img, cv2.resize(img, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)]
        for v in variantes:
            try:
                ok, datos, _, _ = detector.detectAndDecodeMulti(v)
                if ok:
                    encontrados.extend(d for d in datos if d)
            except Exception:
                pass
            if not encontrados:
                try:
                    dato, _, _ = detector.detectAndDecode(v)
                    if dato:
                        encontrados.append(dato)
                except Exception:
                    pass
            if encontrados:
                break
        return list(dict.fromkeys(encontrados))

    def _ocr_local(self, ruta_imagen: str) -> str:
        if pytesseract is None or cv2 is None:
            return ""
        try:
            _, binaria = self.preprocesar_imagen(ruta_imagen)
            try:
                return pytesseract.image_to_string(binaria, lang="spa", config="--psm 6")
            except Exception:
                return pytesseract.image_to_string(binaria, config="--psm 6")
        except Exception:
            return ""

    def _cargar_logos(self):
        self._logos = []
        logos_dir = os.path.join(self.assets_dir, "logos_referencia")
        if self.orb is None or not os.path.isdir(logos_dir):
            return
        for archivo in sorted(os.listdir(logos_dir)):
            if not archivo.lower().endswith((".png", ".jpg", ".jpeg")):
                continue
            ref = cv2.imread(os.path.join(logos_dir, archivo), cv2.IMREAD_GRAYSCALE)
            if ref is None:
                continue
            escala = 320.0 / max(ref.shape)
            if escala != 1.0:
                ref = cv2.resize(ref, None, fx=escala, fy=escala, interpolation=cv2.INTER_AREA if escala < 1 else cv2.INTER_CUBIC)
            kp, des = self.orb.detectAndCompute(ref, None)
            if des is not None and len(kp) >= 10:
                self._logos.append((_entidad_desde_archivo(os.path.splitext(archivo)[0]), kp, des))

    def _inliers_logo(self, kp_ref, des_ref, kp_img, des_img) -> int:
        try:
            pares = self.bf.knnMatch(des_ref, des_img, k=2)
        except cv2.error:
            return 0
        buenos = [p[0] for p in pares if len(p) == 2 and p[0].distance < 0.75 * p[1].distance]
        if len(buenos) < 12:
            return 0
        src = np.float32([kp_ref[m.queryIdx].pt for m in buenos]).reshape(-1, 1, 2)
        dst = np.float32([kp_img[m.trainIdx].pt for m in buenos]).reshape(-1, 1, 2)
        try:
            H, mask = cv2.findHomography(src, dst, cv2.RANSAC, 5.0)
        except cv2.error:
            return 0
        if H is None or mask is None:
            return 0
        inliers = int(mask.sum())
        det = abs(float(np.linalg.det(H[:2, :2])))
        if not (0.02 < det < 25) or inliers / len(buenos) < 0.45:
            return 0
        return inliers

    def analizar_logotipo(self, img_gris) -> dict:
        if self._logos is None:
            self._cargar_logos()
        if not self._logos:
            return {"logotipo_detectado": None, "coincidencias_orb": 0}
        alto, ancho = img_gris.shape[:2]
        mejor_ent, mejor = None, 0
        for variante in (img_gris, cv2.bitwise_not(img_gris)):
            for roi in (variante[0:int(alto * 0.28), 0:ancho], variante):
                kp, des = self.orb.detectAndCompute(roi, None)
                if des is None or len(kp) < 10:
                    continue
                for entidad, kp_ref, des_ref in self._logos:
                    n = self._inliers_logo(kp_ref, des_ref, kp, des)
                    if n > mejor:
                        mejor, mejor_ent = n, entidad
                if mejor >= 10:
                    break
            if mejor >= 10:
                break
        if mejor >= 10:
            return {"logotipo_detectado": mejor_ent, "coincidencias_orb": mejor}
        return {"logotipo_detectado": None, "coincidencias_orb": mejor}

    def evaluar_mensaje(self, tipo_contenido: str, ruta_o_texto: str, texto_ocr: str = "") -> str:
        info_logo = {"logotipo_detectado": None, "coincidencias_orb": 0}
        qr_urls, modo, extras = [], tipo_contenido, []

        if tipo_contenido == "imagen":
            ocr = texto_ocr
            if cv2 is not None and os.path.exists(ruta_o_texto):
                try:
                    gris, _ = self.preprocesar_imagen(ruta_o_texto)
                    info_logo = self.analizar_logotipo(gris)
                    qr_urls = self.leer_qr(ruta_o_texto)
                except Exception as e:
                    self.advertencias.append(f"No se pudo analizar la imagen: {e}")
                if not (ocr or "").strip():
                    ocr = self._ocr_local(ruta_o_texto)
                    if ocr.strip():
                        extras.append("Texto leído con OCR local de respaldo")
            texto_crudo = limpiar_ruido_ocr(ocr)
            if qr_urls:
                texto_crudo = (texto_crudo + " " + " ".join(qr_urls)).strip()
        else:
            texto_crudo = (ruta_o_texto or "").strip()
            urls_solas = extraer_urls(limpiar_entrada(texto_crudo))
            if tipo_contenido == "url" or (len(urls_solas) == 1 and len(texto_crudo.split()) == 1):
                modo = "url"

        return self._evaluar_texto(texto_crudo, info_logo, qr_urls, modo, extras)

    def _evaluar_texto(self, texto_crudo, info_logo, qr_urls, modo, extras) -> str:
        ofus = analizar_ofuscacion(texto_crudo)
        hosts_ofuscados = set()
        if ofus["en_url"]:
            for tok in texto_crudo.split():
                if analizar_ofuscacion(tok)["en_url"]:
                    for u in extraer_urls(limpiar_entrada(tok)):
                        d = descomponer_url(u)
                        if d and d["host"]:
                            hosts_ofuscados.add(d["host"])
        texto = limpiar_entrada(texto_crudo)

        if not texto.strip():
            return self._json({
                "nivel_riesgo": "SEGURO", "titulo": TITULOS["SEGURO"], "probabilidad_total": 0.0,
                "probabilidad_ml": 0.0, "probabilidades_clase": {"p0": 100.0, "p1": 0.0, "p2": 0.0},
                "senales_sociales": [], "texto_extraido": "", "modo": modo,
                "regex": {"urls": [], "detalle_urls": [], "score_regex": 0.0},
                "base_datos": {"reportado_en_bd": False, "coincidencias": []},
                "logotipo": info_logo, "qr_urls": qr_urls, "ofuscacion": ofus,
                "razones": ["No se encontró texto analizable en el contenido."],
                "recomendacion": "Si ves un mensaje dudoso, sube una captura donde el texto se lea completo.",
                "advertencias": self.advertencias,
            })

        rg = self.analizar_texto_y_urls(texto, hosts_ofuscados, ofus)
        bd = self.verificar_base_datos(rg["urls"], rg["telefonos"])
        probs = self.predecir_probs(texto_crudo)
        senales = self.detectar_senales_sociales(texto, ofus)
        p0, p1, p2 = probs["p0"], probs["p1"], probs["p2"]
        rx = rg["score_regex"]

        senales_fuertes = [s for s in senales if s not in SENALES_DEBILES]
        senales_debiles = [s for s in senales if s in SENALES_DEBILES]
        pide_datos = "Solicita códigos o datos por mensaje" in senales
        ofuscado = ofus["texto_ofuscado"]
        hay_url_no_oficial = bool(rg["enlaces_sospechosos"] or rg["acortadores"] or rg["enlaces_mensajeria"])
        tiene_marca = bool(rg["entidades_mencionadas"])
        n_gatillo = len(rg["palabras_gatillo"])
        hay_redireccion = bool(rg["redirecciones"])
        confiables = len(rg["enlaces_oficiales"]) + len(rg["enlaces_conocidos"])

        logo = info_logo.get("logotipo_detectado")
        logo_incongruente = bool(logo) and rx > 0.25 and (
                hay_url_no_oficial or (rg["urls"] and logo not in rg["entidades_enlaces_oficiales"]))

        evidencia_dura = bd["reportado_en_bd"] or bool(rg["suplantaciones"])
        solo_link_oficial = (
                confiables > 0 and not hay_url_no_oficial and not evidencia_dura and not senales_fuertes
                and not ofuscado and not hay_redireccion and not rg["correo_gratuito_con_marca"]
        )

        if modo == "url":
            if evidencia_dura or rx >= 0.85:
                nivel = "ALTO_RIESGO"
            elif rx >= 0.45 or hay_url_no_oficial:
                nivel = "SOSPECHOSO"
            else:
                nivel = "SEGURO"
            mezcla = rx
        else:
            if evidencia_dura:
                nivel = "ALTO_RIESGO"
            elif solo_link_oficial:
                nivel = "SEGURO"
            elif (
                    rx >= 0.85
                    or (pide_datos and (rx >= 0.50 or p2 >= 0.70 or hay_url_no_oficial or ofuscado))
                    or (tiene_marca and hay_url_no_oficial and p2 >= 0.45)
                    or (logo_incongruente and p2 >= 0.45)
                    or (hay_url_no_oficial and p2 >= 0.82)
                    or (ofuscado and (hay_url_no_oficial or senales_fuertes))
                    or (rg["correo_gratuito_con_marca"] and (senales or n_gatillo >= 1))
            ):
                nivel = "ALTO_RIESGO"
            elif (
                    len(senales_fuertes) >= 2
                    or (len(senales_fuertes) == 1 and (hay_url_no_oficial or n_gatillo >= 1 or p1 + p2 >= 0.60))
                    or len(senales_debiles) >= 2
                    or (senales_debiles and (hay_url_no_oficial or p1 + p2 >= 0.40))
                    or rx >= 0.45
                    or (hay_url_no_oficial and (p1 + p2) >= 0.55)
                    or (n_gatillo >= 2 and (p1 + p2) >= 0.75)
                    or ofuscado or hay_redireccion or logo_incongruente
            ):
                nivel = "SOSPECHOSO"
            else:
                nivel = "SEGURO"
            mezcla = min(1.0, max(p2 + 0.50 * p1, rx, 0.5 * (p1 + p2) + 0.5 * rx))

        bajo, alto = RANGOS[nivel]
        score_final = min(alto, max(bajo, mezcla))

        razones = list(extras)
        if bd["reportado_en_bd"]:
            razones.append("El enlace o número coincide con la base de fraudes reportados.")
        razones += rg["suplantaciones"]
        if hosts_ofuscados:
            razones.append("Un enlace usa letras de otro alfabeto para parecerse a un sitio real.")
        for a in rg["detalle_urls"]:
            if a["categoria"] in ("sospechosa", "acortador", "mensajeria") and not a.get("suplantacion"):
                razones.append(f"{a['url']}: {a['hallazgos'][0]}")
        razones += [f"Patrón de engaño: {s}" for s in senales]
        if qr_urls:
            razones.append("La captura incluye un código QR con enlace (revisado igual que cualquier URL).")
        if logo_incongruente:
            razones.append(f"Aparece el logotipo de {logo}, pero los enlaces no son de {logo}.")
        if rg["correo_gratuito_con_marca"]:
            razones.append("Menciona una empresa pero pide contactar desde un correo gratuito.")
        if rg["palabras_gatillo"]:
            razones.append("Palabras de presión o riesgo: " + ", ".join(rg["palabras_gatillo"][:6]) + ".")
        if modo != "url" and (p1 + p2) >= 0.60 and self.ml_confiable:
            razones.append(f"El modelo de IA lo parece fraude con {round((p1 + p2) * 100)}% de probabilidad.")
        if nivel == "SEGURO" and rg["enlaces_oficiales"]:
            razones.append("Todos los enlaces pertenecen a dominios oficiales verificados.")
        if not razones:
            razones.append("No se detectaron señales de fraude." if nivel == "SEGURO" else "Combinación de señales leves.")

        return self._json({
            "nivel_riesgo": nivel, "titulo": TITULOS[nivel],
            "probabilidad_total": round(score_final * 100, 1),
            "probabilidad_ml": round((p1 + p2) * 100, 1),
            "probabilidades_clase": {k: round(v * 100, 1) for k, v in probs.items()},
            "senales_sociales": senales, "texto_extraido": texto, "modo": modo,
            "regex": rg, "base_datos": bd, "logotipo": info_logo, "qr_urls": qr_urls,
            "ofuscacion": ofus, "razones": razones, "recomendacion": RECOMENDACION[nivel],
            "advertencias": self.advertencias,
        })

    @staticmethod
    def _json(obj) -> str:
        def conv(o):
            if isinstance(o, (np.integer,)):
                return int(o)
            if isinstance(o, (np.floating,)):
                return float(o)
            if isinstance(o, (set, frozenset)):
                return sorted(o)
            raise TypeError(type(o))
        return json.dumps(obj, ensure_ascii=False, default=conv)


# ═════════════════════════════ PUNTO DE ENTRADA (Android / escritorio) ════════
_MOTORES = {}


def _obtener_motor(assets_dir: str, db_dir: str = None) -> MotorSmishingHibrido:
    clave = (assets_dir, db_dir)
    if clave not in _MOTORES:
        _MOTORES[clave] = MotorSmishingHibrido(assets_dir, db_dir)
    return _MOTORES[clave]


def analizar_desde_android(assets_dir: str, tipo: str, dato: str, texto_ocr: str = "", db_dir: str = None) -> str:
    return _obtener_motor(assets_dir, db_dir).evaluar_mensaje(tipo, dato, texto_ocr)


def reportar_indicador_desde_android(assets_dir: str, tipo: str, valor: str, entidad: str = "", db_dir: str = None) -> bool:
    return _obtener_motor(assets_dir, db_dir).registrar_indicador(tipo, valor, entidad)


def corregir_veredicto_desde_android(assets_dir: str, texto: str, etiqueta: int, db_dir: str = None) -> bool:
    return _obtener_motor(assets_dir, db_dir).registrar_retroalimentacion(texto, etiqueta)