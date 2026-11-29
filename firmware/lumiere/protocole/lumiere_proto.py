"""Implémentation de référence du protocole du module lumière (voir firmware/lumiere/PROTOCOLE.md).

Même charge utile sur les deux transports :
- bus d'accessoires (série 115 200 bauds) : COBS(charge + CRC-16/CCITT-FALSE petit-boutiste) puis 0x00 ;
- BLE : la charge est écrite telle quelle dans la caractéristique Commande, l'état arrive par notification.

Sert de modèle pour l'appli mobile et de banc de test pour le firmware.
"""
import struct

# Types de trame
ANNONCE = 0x01
GET_CONFIG = 0x10
SET_SCENE = 0x11
OFF = 0x12
GET_ETAT = 0x13
CONFIG = 0x90
ETAT = 0x93
ERREUR = 0x9F

# Bits de l'octet d'état
STABLE = 0x01
LIMITE_THERMIQUE = 0x02
CHIEN_DE_GARDE = 0x04
SOURCE_EN_DEFAUT = 0x08
VERROU_LASER = 0x10

# Codes d'erreur
ERR_TRAME = 0x01
ERR_SOURCE_INCONNUE = 0x02
ERR_PLUSIEURS_SPOTS = 0x03
ERR_NIVEAU = 0x04
ERR_THERMIQUE = 0x05

MODULE_LUMIERE = 0x02


# ---------- CRC et COBS ----------
def crc16_ccitt(data, crc=0xFFFF):
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def cobs_encode(data):
    out = bytearray([0])
    code_idx, code = 0, 1
    for b in data:
        if b == 0:
            out[code_idx] = code
            code_idx, code = len(out), 1
            out.append(0)
        else:
            out.append(b)
            code += 1
            if code == 0xFF:
                out[code_idx] = code
                code_idx, code = len(out), 1
                out.append(0)
    out[code_idx] = code
    return bytes(out)


def cobs_decode(data):
    out = bytearray()
    i = 0
    while i < len(data):
        code = data[i]
        if code == 0:
            raise ValueError("octet nul dans une trame COBS")
        i += 1
        out += data[i:i + code - 1]
        i += code - 1
        if code < 0xFF and i < len(data):
            out.append(0)
    return bytes(out)


def vers_bus(charge):
    """Charge utile -> octets à émettre sur le bus série."""
    return cobs_encode(charge + struct.pack("<H", crc16_ccitt(charge))) + b"\x00"


def depuis_bus(trame):
    """Octets reçus (sans le 0x00 final) -> charge utile ; lève ValueError si le CRC est faux."""
    brut = cobs_decode(trame)
    if len(brut) < 4:
        raise ValueError("trame trop courte")
    charge, crc = brut[:-2], struct.unpack("<H", brut[-2:])[0]
    if crc16_ccitt(charge) != crc:
        raise ValueError("CRC faux")
    return charge


# ---------- trames ----------
def set_scene(seq, sources, duree_max_s=0):
    """sources : liste de (index_source, niveau 0..1000). Les sources absentes sont éteintes."""
    body = struct.pack("<BB", duree_max_s, len(sources))
    for idx, niv in sources:
        if not 0 <= niv <= 1000:
            raise ValueError("niveau hors plage")
        body += struct.pack("<BH", idx, niv)
    return struct.pack("<BB", SET_SCENE, seq) + body


def off(seq):
    return struct.pack("<BB", OFF, seq)


def get_etat(seq):
    return struct.pack("<BB", GET_ETAT, seq)


def get_config(seq, offset=0):
    return struct.pack("<BBH", GET_CONFIG, seq, offset)


def etat(seq, flags, t_ms, temp_dc, sources):
    """sources : liste de (index, niveau, courant_mA) des sources allumées."""
    body = struct.pack("<BIhB", flags, t_ms, temp_dc, len(sources))
    for idx, niv, ma in sources:
        body += struct.pack("<BHH", idx, niv, ma)
    return struct.pack("<BB", ETAT, seq) + body


def annonce(version=(0, 1, 0), puissance_crete_dw=120, n_sources=13):
    return struct.pack("<BBBBBBHB", ANNONCE, 0, MODULE_LUMIERE, *version, puissance_crete_dw, n_sources)


def config_bloc(seq, offset, total, data):
    return struct.pack("<BBHH", CONFIG, seq, offset, total) + data


def erreur(seq, code):
    return struct.pack("<BBB", ERREUR, seq, code)


def decoder(charge):
    """Charge utile -> dict lisible."""
    t, seq = charge[0], charge[1]
    b = charge[2:]
    if t == SET_SCENE:
        duree, n = struct.unpack_from("<BB", b)
        src = [struct.unpack_from("<BH", b, 2 + 3 * i) for i in range(n)]
        return {"type": "SET_SCENE", "seq": seq, "duree_max_s": duree, "sources": src}
    if t == ETAT:
        flags, t_ms, temp, n = struct.unpack_from("<BIhB", b)
        src = [struct.unpack_from("<BHH", b, 8 + 5 * i) for i in range(n)]
        return {"type": "ETAT", "seq": seq, "stable": bool(flags & STABLE), "flags": flags, "t_ms": t_ms,
                "temperature_c": temp / 10, "sources": src}
    if t == OFF:
        return {"type": "OFF", "seq": seq}
    if t == GET_ETAT:
        return {"type": "GET_ETAT", "seq": seq}
    if t == GET_CONFIG:
        return {"type": "GET_CONFIG", "seq": seq, "offset": struct.unpack_from("<H", b)[0]}
    if t == CONFIG:
        off_, tot = struct.unpack_from("<HH", b)
        return {"type": "CONFIG", "seq": seq, "offset": off_, "total": tot, "data": bytes(b[4:])}
    if t == ANNONCE:
        mod, ma, mi, pa, p, n = struct.unpack_from("<BBBBHB", b)
        return {"type": "ANNONCE", "module": mod, "version": (ma, mi, pa), "puissance_crete_w": p / 10, "n_sources": n}
    if t == ERREUR:
        return {"type": "ERREUR", "seq": seq, "code": b[0]}
    raise ValueError("type inconnu 0x%02x" % t)
