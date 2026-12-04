"""python -m pytest firmware/lumiere/protocole -q"""
import os
import random

import lumiere_proto as P


def test_crc_vecteur_reference():
    assert P.crc16_ccitt(b"123456789") == 0x29B1


def test_cobs_aller_retour():
    rng = random.Random(3)
    cas = [b"", b"\x00", b"\x00\x00", b"\x11\x22\x00\x33", bytes(range(1, 255)), bytes(range(256)) * 2]
    cas += [bytes(rng.randrange(4) for _ in range(rng.randrange(600))) for _ in range(200)]
    for c in cas:
        e = P.cobs_encode(c)
        assert 0 not in e
        assert P.cobs_decode(e) == c


def test_trame_bus_et_crc():
    charge = P.set_scene(7, [(2, 1000), (10, 400)], duree_max_s=30)
    t = P.vers_bus(charge)
    assert t[-1] == 0 and 0 not in t[:-1]
    assert P.depuis_bus(t[:-1]) == charge
    abime = bytearray(t[:-1])
    abime[3] ^= 0x40
    try:
        P.depuis_bus(bytes(abime))
        assert False, "CRC non détecté"
    except ValueError:
        pass


def test_decodage():
    d = P.decoder(P.set_scene(7, [(2, 1000), (10, 400)], duree_max_s=30))
    assert d == {"type": "SET_SCENE", "seq": 7, "duree_max_s": 30, "sources": [(2, 1000), (10, 400)]}
    e = P.decoder(P.etat(7, P.STABLE, 123456, 312, [(2, 1000, 700)]))
    assert e["stable"] and e["temperature_c"] == 31.2 and e["sources"] == [(2, 1000, 700)]
    a = P.decoder(P.annonce((0, 1, 0), 120, 13))
    assert a["module"] == P.MODULE_LUMIERE and a["puissance_crete_w"] == 12.0
    c = P.decoder(P.config_bloc(1, 200, 3000, b'{"a":1}'))
    assert c["offset"] == 200 and c["total"] == 3000 and c["data"] == b'{"a":1}'


def test_taille_max_ble():
    # une scène complète (12 sources) tient dans une écriture BLE sans MTU étendu (20 octets) ? Non : 40 octets.
    # On exige un MTU négocié >= 64, ce que font iOS (185) et Android (247+).
    assert len(P.set_scene(1, [(i, 500) for i in range(12)])) == 40
    assert len(P.etat(1, 1, 0, 0, [(i, 500, 350) for i in range(12)])) == 70
