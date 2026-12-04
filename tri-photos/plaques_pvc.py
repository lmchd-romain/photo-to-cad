"""Plaques 2440 × 1220 : fichiers d'impression et d'usinage CNC de la boîte en mélaminé blanc 19 mm.

Assemblage en ONGLET à 45° (Romain veut 4 panneaux au même format) : chaque face imprimée fait 1000 × 1000, le dessin
ne change pas ; les chants qui se rejoignent sont chanfreinés à 45° (la face imprimée garde 1000, la face arrière
déborde de E = 19 mm), et les panneaux sont tenus par des Clamex P (Lamello, démontables à la clé), 3 par onglet.
  - dessous : chants gauche, droit et arrière en onglet ;
  - murs de côté : chant bas et chant arrière en onglet ;
  - mur arrière : chant bas, gauche et droit en onglet.
Repère de la boîte inchangé : les faces imprimées se rejoignent exactement sur les arêtes intérieures (X = ±500,
Y = 500, Z = 0), le dessin des murs commence à Z = 0.

Repère des plaques : origine au coin bas-gauche de la plaque, face imprimée vers le haut, mm. Panneaux calés en bas
à droite, empreintes (face arrière, chanfreins compris) à MARGE mm des bords et ECART mm entre elles.

Sorties (dossier plaques/) :
  plaqueN_visuel.pdf : le visuel en CMJN, BORD_PERDU mm de bord perdu autour de chaque face de 1000 × 1000 ;
  plaqueN_trait_coupe.pdf / .dxf : le trait de coupe rouge seul = contour de la face imprimée (CutContour / DECOUPE) ;
  plaqueN_usinage.dxf : face imprimée vers le haut :
      DECOUPE_DROITE : chants coupés droits (fraise droite, sur le trait) ;
      CHANFREIN_45 : chants en onglet : arête de la face imprimée ; fraise en V à 90°, pointe à E mm à l'extérieur
          et E mm de profondeur (ou lame inclinée à 45°) : la face arrière déborde de E mm ;
      EMPREINTE : contour de la face arrière (chanfreins compris), pour l'imbrication ;
      CLAMEX : milieu de chaque Clamex P, sur l'arête de l'onglet (rainure à usiner dans le chanfrein, à mi-largeur) ;
      PLAQUE : contour de la plaque, à ne pas usiner.
"""
import json
from pathlib import Path

from reportlab.lib.colors import CMYKColorSep

from boite_pvc import EPAISSEUR as E, FACES_MUR, IDS
from feuilles_orientation import COUL, FACES_IMPRIMEES, FORMATS, TEINTE_BANDE, M, CanvasCMJN, page, polygone

ICI = Path(__file__).parent
SORTIE = ICI / "plaques"
PW, PH = 2440.0, 1220.0          # plaque
L = 1000.0                       # dessin d'un panneau
MARGE = 20.0                     # des empreintes aux bords droit et bas de la plaque
ECART = 40.0                     # entre deux empreintes
BORD_PERDU = 5.0
COUPE = CMYKColorSep(0, 1, 1, 0, spotName="CutContour")   # rouge, couleur d'accompagnement des RIP de découpe
POS = (100.0, 500.0, 900.0)      # Cabineo le long de chaque jonction, depuis le bord du dessin

# chants en onglet de chaque panneau (g, d, b, h = gauche, droite, bas, haut, vus côté imprimé)
ONGLETS = {("dessous", "recto"): "gdh", ("mur", "gauche"): "bd", ("mur", "droite"): "bg", ("mur", "arriere"): "bgd"}
PLAQUES = {
    "plaque1": [("dessous", ("dessous", "recto")), ("mur de côté gauche", ("mur", "gauche"))],
    "plaque2": [("mur de côté droit", ("mur", "droite")), ("mur arrière", ("mur", "arriere"))],
}


def clamex(quoi):
    """Milieux des Clamex P sur les arêtes en onglet, dans le repère du dessin (u, v)."""
    pts = []
    for c in ONGLETS[quoi]:
        pts += {"g": [(0, p) for p in POS], "d": [(L, p) for p in POS],
                "b": [(p, 0) for p in POS], "h": [(p, L) for p in POS]}[c]
    return pts


def dessiner(c, quoi):
    F = FORMATS["1m"]
    genre, cote = quoi
    if genre == "dessous":
        page(c, F, cote, fin=False)
    else:
        page(c, F, cote, pose=FACES_MUR[cote], ids=IDS[cote], fin=False)


def placer(panneaux):
    """Faces imprimées (x, y, 1000, 1000) et empreintes (face arrière), calées en bas à droite de la plaque."""
    out, x = [], PW - MARGE
    for titre, quoi in reversed(panneaux):
        o = ONGLETS[quoi]
        g, d, b, h = [E if k in o else 0 for k in "gdbh"]
        x -= L + g + d
        out.append({"titre": titre, "quoi": quoi, "empreinte": (x, MARGE, L + g + d, L + b + h),
                    "coupe": (x + g, MARGE + b, L, L), "dessin": (x + g, MARGE + b)})
        x -= ECART
    return out[::-1]


def panneau(c, p):
    """Le dessin, avec ses 4 bandes prolongées sous lui jusqu'au bord de la découpe + le bord perdu (onglets compris)."""
    F = FORMATS["1m"]
    genre, cote = p["quoi"]
    pose = FACES_IMPRIMEES[cote] if genre == "dessous" else FACES_MUR[cote]
    og = od = ob = oh = F["bande"] + BORD_PERDU
    h = F["zone"] / 2
    x0, y0 = p["dessin"]
    c.saveState()
    c.translate(M(x0 + F["cx"]), M(y0 + F["cy"]))
    for place, pts in {
        "devant": [(-h, -h), (h, -h), (h + od, -h - ob), (-h - og, -h - ob)],
        "fond": [(-h, h), (h, h), (h + od, h + oh), (-h - og, h + oh)],
        "gauche": [(-h, -h), (-h, h), (-h - og, h + oh), (-h - og, -h - ob)],
        "droite": [(h, -h), (h, h), (h + od, h + oh), (h + od, -h - ob)],
    }.items():
        polygone(c, pts, COUL[pose[place]], TEINTE_BANDE)
    c.restoreState()
    c.saveState()
    c.translate(M(x0), M(y0))
    dessiner(c, p["quoi"])
    c.restoreState()


def pdf(chemin, places, visuel):
    c = CanvasCMJN(str(chemin), pagesize=(M(PW), M(PH)))
    c.setTitle(f"{chemin.stem} - {PW:.0f} x {PH:.0f}")
    if visuel:
        for p in places:
            panneau(c, p)
    else:
        c.setStrokeColor(COUPE)
        c.setStrokeOverprint(True)
        c.setLineWidth(0.5)
        for p in places:
            x, y, w, h = p["coupe"]
            c.rect(M(x), M(y), M(w), M(h), stroke=1, fill=0)
    c.showPage()
    c.save()


def dxf(chemin, places, calques):
    COULEURS = {"DECOUPE": 1, "DECOUPE_DROITE": 1, "CHANFREIN_45": 6, "EMPREINTE": 8, "CLAMEX": 3, "PLAQUE": 8}
    t = ["0", "SECTION", "2", "HEADER", "9", "$INSUNITS", "70", "4", "0", "ENDSEC",
         "0", "SECTION", "2", "TABLES", "0", "TABLE", "2", "LAYER", "70", str(len(calques))]
    for n in calques:
        t += ["0", "LAYER", "2", n, "70", "0", "62", str(COULEURS[n]), "6", "CONTINUOUS"]
    t += ["0", "ENDTAB", "0", "ENDSEC", "0", "SECTION", "2", "ENTITIES"]

    def poly(calque, pts):
        o = ["0", "POLYLINE", "8", calque, "62", str(COULEURS[calque]), "66", "1", "70", "1", "10", "0", "20", "0", "30", "0"]
        for px, py in pts:
            o += ["0", "VERTEX", "8", calque, "10", f"{px:.3f}", "20", f"{py:.3f}", "30", "0"]
        return o + ["0", "SEQEND", "8", calque]

    def ligne(calque, a, b):
        return ["0", "LINE", "8", calque, "62", str(COULEURS[calque]), "10", f"{a[0]:.3f}", "20", f"{a[1]:.3f}", "30", "0",
                "11", f"{b[0]:.3f}", "21", f"{b[1]:.3f}", "31", "0"]

    for p in places:
        x, y, w, h = p["coupe"]
        if "DECOUPE" in calques:
            t += poly("DECOUPE", [(x, y), (x + w, y), (x + w, y + h), (x, y + h)])
        cotes = {"b": ((x, y), (x + w, y)), "d": ((x + w, y), (x + w, y + h)),
                 "h": ((x + w, y + h), (x, y + h)), "g": ((x, y + h), (x, y))}
        for k, (a, b) in cotes.items():
            n = "CHANFREIN_45" if k in ONGLETS[p["quoi"]] else "DECOUPE_DROITE"
            if n in calques:
                t += ligne(n, a, b)
        if "EMPREINTE" in calques:
            ex, ey, ew, eh = p["empreinte"]
            t += poly("EMPREINTE", [(ex, ey), (ex + ew, ey), (ex + ew, ey + eh), (ex, ey + eh)])
        if "CLAMEX" in calques:
            for u, v in clamex(p["quoi"]):
                t += ["0", "POINT", "8", "CLAMEX", "10", f"{x + u:.3f}", "20", f"{y + v:.3f}", "30", "0"]
                t += ["0", "CIRCLE", "8", "CLAMEX", "62", "3", "10", f"{x + u:.3f}", "20", f"{y + v:.3f}", "30", "0", "40", "5"]
    if "PLAQUE" in calques:
        t += poly("PLAQUE", [(0, 0), (PW, 0), (PW, PH), (0, PH)])
    t += ["0", "ENDSEC", "0", "EOF"]
    chemin.write_text("\n".join(t) + "\n")


def main():
    SORTIE.mkdir(exist_ok=True)
    for ancien in list(SORTIE.glob("*_decoupe.*")) + list(SORTIE.glob("*_usinage_*.dxf")):
        ancien.unlink()
    resume = {}
    for nom, panneaux in PLAQUES.items():
        places = placer(panneaux)
        pdf(SORTIE / f"{nom}_visuel.pdf", places, True)
        pdf(SORTIE / f"{nom}_trait_coupe.pdf", places, False)
        dxf(SORTIE / f"{nom}_trait_coupe.dxf", places, ["DECOUPE"])
        dxf(SORTIE / f"{nom}_usinage.dxf", places, ["DECOUPE_DROITE", "CHANFREIN_45", "EMPREINTE", "CLAMEX", "PLAQUE"])
        resume[nom] = [{"panneau": p["titre"], "face_imprimee_mm": [round(v, 2) for v in p["coupe"]],
                        "empreinte_mm": [round(v, 2) for v in p["empreinte"]], "onglets": ONGLETS[p["quoi"]],
                        "dessin_origine_mm": list(p["dessin"])} for p in places]
        print(nom, [(p["titre"], p["coupe"], p["empreinte"]) for p in places])
    (SORTIE / "plaques.json").write_text(json.dumps({"epaisseur_mm": E, "assemblage": "onglets 45° + Clamex P", "plaques": resume}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
