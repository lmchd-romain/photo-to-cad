"""Plaques 2440 × 1220 : fichiers d'impression et d'usinage CNC de la boîte en mélaminé blanc 19 mm.

La boîte : un dessous de 1000 × 1000, deux murs de côté (on en monte un, à gauche ou à droite) et un mur arrière,
assemblés par des Cabineo X (Lamello) pour monter et démonter vite, toujours au même endroit.

Assemblage (repère de la boîte : origine au centre du dessus du dessous, X droite, Y fond, Z haut, mm) :
  - le dessous est posé au sol : X, Y dans [-500, 500], Z dans [-E, 0] ;
  - un mur de côté est posé au sol contre le chant gauche (ou droit) du dessous : face intérieure en X = -500
    (ou +500), Y dans [-500, 500], Z dans [-E, 1000] ; il fait donc 1000 × (1000 + E) ;
  - le mur arrière est posé au sol contre le chant arrière du dessous et couvre le bout des murs de côté : face
    intérieure en Y = 500, X dans [-500 - E, 500 + E], Z dans [-E, 1000] ; il fait (1000 + 2E) × (1000 + E).
Le dessin de 1000 × 1000 de chaque mur commence au niveau du dessus du dessous (Z = 0) : les bandes de E mm en
bas (et sur les côtés du mur arrière), cachées par les chants, prolongent simplement les bandes de couleur.

Cabineo X : le boîtier se loge dans la face NON imprimée de la pièce dont le chant vient contre l'autre, la vis
sort par ce chant, à mi-épaisseur, et entre dans la face de l'autre pièce :
  - dessous -> murs : 3 par chant (gauche, droit, arrière), boîtiers sous le dessous ;
  - mur de côté -> mur arrière : 3 au chant arrière du mur de côté, boîtiers sur sa face extérieure.
La forme exacte des poches vient des macros CAO de Lamello : les fichiers ne donnent que les positions.

Repère des plaques : origine au coin bas-gauche de la plaque, face imprimée vers le haut, mm. Panneaux calés en bas
à droite, à MARGE mm des bords, ECART mm entre eux.

Sorties (dossier plaques/) :
  plaqueN_visuel.pdf : le visuel en CMJN, BORD_PERDU mm de bord perdu ;
  plaqueN_trait_coupe.pdf / .dxf : le trait de coupe rouge seul (CutContour dans le PDF, calque DECOUPE dans le DXF) ;
  plaqueN_usinage_face.dxf : face imprimée vers le haut : DECOUPE, CABINEO_VIS (points d'entrée des vis dans les
      faces, dans les bandes cachées), PLAQUE (contour, à ne pas usiner) ;
  plaqueN_usinage_dos.dxf : plaque retournée gauche-droite (x -> 2440 - x), face non imprimée vers le haut :
      DECOUPE, CABINEO_BOITIER (point de sortie de chaque vis sur le chant + trait vers l'intérieur = axe du boîtier),
      PLAQUE.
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
MARGE = 20.0                     # des panneaux aux bords droit et bas de la plaque
ECART = 40.0                     # entre deux panneaux
BORD_PERDU = 5.0
COUPE = CMYKColorSep(0, 1, 1, 0, spotName="CutContour")   # rouge, couleur d'accompagnement des RIP de découpe
POS = (100.0, 500.0, 900.0)      # Cabineo le long de chaque jonction, depuis le bord du dessin

# panneaux : surplus de découpe autour du dessin (gauche, droite, bas, haut), vu côté imprimé
SURPLUS = {("dessous", "recto"): (0, 0, 0, 0), ("mur", "gauche"): (0, 0, E, 0), ("mur", "droite"): (0, 0, E, 0),
           ("mur", "arriere"): (E, E, E, 0)}
PLAQUES = {
    "plaque1": [("dessous", ("dessous", "recto")), ("mur de côté gauche", ("mur", "gauche"))],
    "plaque2": [("mur de côté droit", ("mur", "droite")), ("mur arrière", ("mur", "arriere"))],
}


def cabineo(quoi):
    """Positions des Cabineo dans le repère du dessin (u, v), vu côté imprimé.
    Renvoie (boitiers, vis) : boitiers = [(u, v, du, dv)] point de sortie de la vis sur le chant et direction vers
    l'intérieur de la pièce (le boîtier est sur l'autre face) ; vis = [(u, v)] points d'entrée dans la face imprimée."""
    m = -E / 2
    if quoi == ("dessous", "recto"):        # chants gauche, droit et arrière (fond = haut du dessin)
        return ([(0, p, 1, 0) for p in POS] + [(L, p, -1, 0) for p in POS] + [(p, L, 0, -1) for p in POS]), []
    if quoi == ("mur", "gauche"):           # vu de l'intérieur, la droite du mur gauche est le fond
        return [(L, p, -1, 0) for p in POS], [(p, m) for p in POS]
    if quoi == ("mur", "droite"):           # vu de l'intérieur, la gauche du mur droit est le fond
        return [(0, p, 1, 0) for p in POS], [(p, m) for p in POS]
    if quoi == ("mur", "arriere"):          # reçoit le dessous (en bas) et un mur de côté de chaque côté
        return [], [(p, m) for p in POS] + [(m, p) for p in POS] + [(L - m, p) for p in POS]
    raise ValueError(quoi)


def dessiner(c, quoi):
    F = FORMATS["1m"]
    genre, cote = quoi
    if genre == "dessous":
        page(c, F, cote, fin=False)
    else:
        page(c, F, cote, pose=FACES_MUR[cote], ids=IDS[cote], fin=False)


def placer(panneaux):
    """Rectangles de découpe (x, y, w, h) et origines des dessins, calés en bas à droite de la plaque."""
    out, x = [], PW - MARGE
    for titre, quoi in reversed(panneaux):
        g, d, b, h = SURPLUS[quoi]
        w, ht = L + g + d, L + b + h
        x -= w
        out.append({"titre": titre, "quoi": quoi, "coupe": (x, MARGE, w, ht), "dessin": (x + g, MARGE + b)})
        x -= ECART
    return out[::-1]


def panneau(c, p):
    """Le dessin, avec ses 4 bandes prolongées sous lui jusqu'au bord de la découpe + le bord perdu (onglets compris)."""
    F = FORMATS["1m"]
    genre, cote = p["quoi"]
    pose = FACES_IMPRIMEES[cote] if genre == "dessous" else FACES_MUR[cote]
    g, d, b, ht = SURPLUS[p["quoi"]]
    og, od, ob, oh = [F["bande"] + s + BORD_PERDU for s in (g, d, b, ht)]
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


def dxf(chemin, places, calques, dos=False):
    """calques : sous-ensemble de DECOUPE, PLAQUE, CABINEO_VIS, CABINEO_BOITIER. dos : plaque retournée (x -> PW - x)."""
    COULEURS = {"DECOUPE": 1, "PLAQUE": 8, "CABINEO_VIS": 5, "CABINEO_BOITIER": 3}
    X = (lambda x: PW - x) if dos else (lambda x: x)
    t = ["0", "SECTION", "2", "HEADER", "9", "$INSUNITS", "70", "4", "0", "ENDSEC",
         "0", "SECTION", "2", "TABLES", "0", "TABLE", "2", "LAYER", "70", str(len(calques))]
    for n in calques:
        t += ["0", "LAYER", "2", n, "70", "0", "62", str(COULEURS[n]), "6", "CONTINUOUS"]
    t += ["0", "ENDTAB", "0", "ENDSEC", "0", "SECTION", "2", "ENTITIES"]

    def poly(calque, pts):
        o = ["0", "POLYLINE", "8", calque, "62", str(COULEURS[calque]), "66", "1", "70", "1", "10", "0", "20", "0", "30", "0"]
        for px, py in pts:
            o += ["0", "VERTEX", "8", calque, "10", f"{X(px):.3f}", "20", f"{py:.3f}", "30", "0"]
        return o + ["0", "SEQEND", "8", calque]

    def ligne(calque, a, b):
        return ["0", "LINE", "8", calque, "62", str(COULEURS[calque]), "10", f"{X(a[0]):.3f}", "20", f"{a[1]:.3f}", "30", "0",
                "11", f"{X(b[0]):.3f}", "21", f"{b[1]:.3f}", "31", "0"]

    for p in places:
        x, y, w, h = p["coupe"]
        if "DECOUPE" in calques:
            t += poly("DECOUPE", [(x, y), (x + w, y), (x + w, y + h), (x, y + h)])
        ox, oy = p["dessin"]
        boitiers, vis = cabineo(p["quoi"])
        if "CABINEO_VIS" in calques:
            for u, v in vis:
                t += ["0", "CIRCLE", "8", "CABINEO_VIS", "62", "5", "10", f"{X(ox + u):.3f}", "20", f"{oy + v:.3f}", "30", "0", "40", "2.5"]
                t += ["0", "POINT", "8", "CABINEO_VIS", "10", f"{X(ox + u):.3f}", "20", f"{oy + v:.3f}", "30", "0"]
        if "CABINEO_BOITIER" in calques:
            for u, v, du, dv in boitiers:
                a = (ox + u, oy + v)
                t += ["0", "POINT", "8", "CABINEO_BOITIER", "10", f"{X(a[0]):.3f}", "20", f"{a[1]:.3f}", "30", "0"]
                t += ligne("CABINEO_BOITIER", a, (a[0] + 40 * du, a[1] + 40 * dv))
    if "PLAQUE" in calques:
        t += poly("PLAQUE", [(0, 0), (PW, 0), (PW, PH), (0, PH)])
    t += ["0", "ENDSEC", "0", "EOF"]
    chemin.write_text("\n".join(t) + "\n")


def main():
    SORTIE.mkdir(exist_ok=True)
    for ancien in list(SORTIE.glob("*_decoupe.*")):
        ancien.unlink()
    resume = {}
    for nom, panneaux in PLAQUES.items():
        places = placer(panneaux)
        pdf(SORTIE / f"{nom}_visuel.pdf", places, True)
        pdf(SORTIE / f"{nom}_trait_coupe.pdf", places, False)
        dxf(SORTIE / f"{nom}_trait_coupe.dxf", places, ["DECOUPE"])
        dxf(SORTIE / f"{nom}_usinage_face.dxf", places, ["DECOUPE", "CABINEO_VIS", "PLAQUE"])
        dxf(SORTIE / f"{nom}_usinage_dos.dxf", places, ["DECOUPE", "CABINEO_BOITIER", "PLAQUE"], dos=True)
        resume[nom] = [{"panneau": p["titre"], "decoupe_mm": [round(v, 2) for v in p["coupe"]],
                        "dessin_origine_mm": list(p["dessin"])} for p in places]
        print(nom, [(p["titre"], p["coupe"][2], p["coupe"][3]) for p in places])
    (SORTIE / "plaques.json").write_text(json.dumps({"epaisseur_mm": E, "plaques": resume}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
