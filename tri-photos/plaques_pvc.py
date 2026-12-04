"""Plaques PVC 2440 × 1220 : fichiers d'impression (avec bord perdu et trait de coupe) et de découpe CNC calés.

Les trois panneaux de 1 m de la boîte sont imprimés à plat, sans marge, sur des plaques de 2440 × 1220, puis
détourés à la CNC. Deux plaques :
  - plaque 1 : dessous (panneau d'orientation) à gauche, mur de côté (côté gauche de la boîte) à droite ;
    (recto seul pour l'instant : passer recto_verso à True pour imprimer aussi les versos)
  - plaque 2 : mur de côté droit à gauche, mur arrière à droite (2 murs de côté : la boîte s'ouvre d'un côté ou de
    l'autre).

Repère commun impression / découpe : origine au coin bas-gauche de la plaque vue côté recto, X le long des
2440 mm, Y le long des 1220 mm, mm. Les panneaux sont calés en bas à droite, à MARGE mm des bords, ECART mm
entre eux ; la découpe se cale sur ce coin. Le verso se retourne autour de cet axe vertical (gauche <-> droite, le bas reste en bas) :
il est dessiné vu de son côté, donc en miroir des positions du recto, et chaque panneau garde le même bord en bas.

Sorties (dossier plaques/) :
  plaque{1,2}_visuel.pdf et plaque{1,2}_trait_coupe.pdf, même page (la plaque entière), superposables :
     visuel seul, et trait de coupe seul ; visuels avec BORD_PERDU mm de bord perdu, trait de coupe
      rouge (couleur d'accompagnement « CutContour », 0,5 pt, en surimpression) ; rien d'autre (ni contour,
      ni cible, ni texte) ;
  plaque{1,2}_decoupe.dxf / .svg : mêmes coordonnées ; calques DECOUPE (carrés de 1000), PLAQUE (contour 2440 × 1220, à ne pas usiner) ;
  plaques_apercu.png (assemblé à part à partir des PDF) : les plaques dessinées avec leurs panneaux.
"""
from pathlib import Path

from reportlab.lib.colors import CMYKColorSep, HexColor, black, white
from reportlab.pdfgen import canvas

from boite_pvc import FACES_MUR, IDS
from feuilles_orientation import FORMATS, M, CanvasCMJN, page

ICI = Path(__file__).parent
SORTIE = ICI / "plaques"
PW, PH = 2440.0, 1220.0          # plaque PVC
L = 1000.0                       # panneau
MARGE = 20.0                     # des panneaux aux bords droit et bas de la plaque
ECART = 40.0                     # entre deux panneaux
BORD_PERDU = 5.0
Y0 = MARGE                       # panneaux calés en bas à droite de la plaque
X_DROITE = PW - MARGE - L        # 1420
X_GAUCHE = X_DROITE - ECART - L  # 380
COUPE = CMYKColorSep(0, 1, 1, 0, spotName="CutContour")   # rouge, couleur d'accompagnement des RIP de découpe
CIBLES = []                      # pas de cibles imprimées : la découpe se cale sur le coin bas-droit de la plaque
CIBLE_D = 10.0

# panneaux posés sur chaque plaque : (nom, x du bord gauche côté recto, page à dessiner au recto, au verso)
PLAQUES = {
    "plaque1": {"recto_verso": False, "panneaux": [   # recto seul pour l'instant (Romain, 2026-12-04)
        ("dessous", X_GAUCHE, ("dessous", "recto"), ("dessous", "verso")),
        ("mur de côté", X_DROITE, ("mur", "gauche"), ("mur", "droite"))]},
    "plaque2": {"recto_verso": False, "panneaux": [
        ("mur de côté droit", X_GAUCHE, ("mur", "droite"), None),   # 4e carré : le côté se monte à gauche ou à droite
        ("mur arrière", X_DROITE, ("mur", "arriere"), None)]},
}


def dessiner(c, quoi):
    F = FORMATS["1m"]
    genre, cote = quoi
    if genre == "dessous":
        page(c, F, cote, fin=False)
    else:
        page(c, F, cote, pose=FACES_MUR[cote], ids=IDS[cote], fin=False)


def panneau(c, nom_form, quoi, x0, y0):
    """Le panneau posé en (x0, y0), avec un bord perdu obtenu en reflétant ses bords (dessiné 9 fois, découpé
    par des masques ; pas de Form XObject : reportlab n'y range pas les transparences)."""
    b = BORD_PERDU
    R = 1.5   # recouvrement : chaque copie reflétée est décalée de R mm vers l'intérieur et passe sous le panneau,
    #           dessiné ensuite par-dessus : sans cela les deux bords lissés tombent au même endroit et les
    #           visionneuses montrent un filet blanc sur le trait de coupe
    # 4 bords et 4 coins reflétés d'abord, puis le panneau lui-même, sans masque, par-dessus
    for sx, sy in [(sx, sy) for sx in (-1, 0, 1) for sy in (-1, 0, 1) if (sx, sy) != (0, 0)] + [(0, 0)]:
        c.saveState()
        if (sx, sy) != (0, 0):
            zx = {-1: (x0 - b, b + R), 0: (x0, L), 1: (x0 + L - R, b + R)}[sx]
            zy = {-1: (y0 - b, b + R), 0: (y0, L), 1: (y0 + L - R, b + R)}[sy]
            p = c.beginPath()
            p.rect(M(zx[0]), M(zy[0]), M(zx[1]), M(zy[1]))
            c.clipPath(p, stroke=0, fill=0)
        # u -> x0 + R - u à gauche, x0 + 2L - R - u à droite, x0 + u au milieu (idem en y)
        tx = {-1: x0 + R, 0: x0, 1: x0 + 2 * L - R}[sx]
        ty = {-1: y0 + R, 0: y0, 1: y0 + 2 * L - R}[sy]
        c.translate(M(tx), M(ty))
        c.scale(-1 if sx else 1, -1 if sy else 1)
        dessiner(c, quoi)
        c.restoreState()


def face_plaque(c, nom, face, panneaux, miroir, visuel=True, coupe=True):
    c.setPageSize((M(PW), M(PH)))
    X = (lambda x, w=0: PW - x - w) if miroir else (lambda x, w=0: x)
    for i, (titre, x, quoi_r, quoi_v) in enumerate(panneaux if visuel else []):
        quoi = quoi_v if miroir else quoi_r
        panneau(c, f"{nom}_{face}_{i}", quoi, X(x, L), Y0)
    # trait de coupe rouge
    if not coupe:
        c.showPage()
        return
    c.saveState()
    c.setStrokeColor(COUPE)
    c.setStrokeOverprint(True)
    c.setLineWidth(0.5)
    for _, x, *_ in panneaux:
        c.rect(M(X(x, L)), M(Y0), M(L), M(L), stroke=1, fill=0)
    c.restoreState()
    # rien d'autre sur la plaque : ni contour, ni cible, ni texte (Romain, 2026-12-04)
    c.showPage()


def dxf(chemin, panneaux, contour=True):
    """contour=False : le trait de coupe rouge seul (un calque, rien d'autre)."""
    lignes = ["0", "SECTION", "2", "HEADER", "9", "$INSUNITS", "70", "4", "0", "ENDSEC",
              "0", "SECTION", "2", "TABLES", "0", "TABLE", "2", "LAYER", "70", "3"]
    calques = (("DECOUPE", 1), ("CIBLES", 5), ("PLAQUE", 8)) if contour else (("DECOUPE", 1),)
    lignes[-1] = str(len(calques))
    for nom, coul in calques:
        lignes += ["0", "LAYER", "2", nom, "70", "0", "62", str(coul), "6", "CONTINUOUS"]
    lignes += ["0", "ENDTAB", "0", "ENDSEC", "0", "SECTION", "2", "ENTITIES"]

    def carre(calque, x, y, w, h):
        pts = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
        out = ["0", "POLYLINE", "8", calque, "62", "1" if calque == "DECOUPE" else "8", "66", "1", "70", "1", "10", "0", "20", "0", "30", "0"]
        for px, py in pts:
            out += ["0", "VERTEX", "8", calque, "10", f"{px:.3f}", "20", f"{py:.3f}", "30", "0"]
        return out + ["0", "SEQEND", "8", calque]

    for _, x, *_ in panneaux:
        lignes += carre("DECOUPE", x, Y0, L, L)
    for cx, cy in CIBLES:
        lignes += ["0", "CIRCLE", "8", "CIBLES", "10", f"{cx:.3f}", "20", f"{cy:.3f}", "30", "0", "40", f"{CIBLE_D / 2:.3f}"]
        lignes += ["0", "POINT", "8", "CIBLES", "10", f"{cx:.3f}", "20", f"{cy:.3f}", "30", "0"]
    if contour:
        lignes += carre("PLAQUE", 0, 0, PW, PH)
    lignes += ["0", "ENDSEC", "0", "EOF"]
    chemin.write_text("\n".join(lignes) + "\n")


def svg(chemin, panneaux):
    def y(v):
        return PH - v   # SVG : Y vers le bas
    el = [f'<rect id="plaque" x="0" y="0" width="{PW:g}" height="{PH:g}" fill="none" stroke="#9a9a9a" stroke-width="0.5"/>']
    for titre, x, *_ in panneaux:
        el.append(f'<rect class="decoupe" x="{x:g}" y="{y(Y0 + L):g}" width="{L:g}" height="{L:g}" fill="none" '
                  f'stroke="#ff0000" stroke-width="0.2"><title>{titre}</title></rect>')
    for cx, cy in CIBLES:
        el.append(f'<circle class="cible" cx="{cx:g}" cy="{y(cy):g}" r="{CIBLE_D / 2:g}" fill="none" stroke="#0000ff" stroke-width="0.2"/>')
    chemin.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="{PW:g}mm" height="{PH:g}mm" '
                      f'viewBox="0 0 {PW:g} {PH:g}">\n<!-- origine du fichier DXF : coin bas-gauche de la plaque, côté recto -->\n'
                      + "\n".join(el) + "\n</svg>\n")


def main():
    SORTIE.mkdir(exist_ok=True)
    for nom, P in PLAQUES.items():
        # deux PDF de même format, superposables : le visuel seul (à imprimer) et le trait de coupe seul
        for suffixe, visuel, coupe in (("visuel", True, False), ("trait_coupe", False, True)):
            c = CanvasCMJN(str(SORTIE / f"{nom}_{suffixe}.pdf"), pagesize=(M(PW), M(PH)))
            c.setTitle(f"{nom} - {suffixe.replace('_', ' ')} - PVC {PW:.0f} x {PH:.0f}")
            face_plaque(c, nom, "recto", P["panneaux"], False, visuel, coupe)
            if P["recto_verso"]:
                face_plaque(c, nom, "verso", P["panneaux"], True, visuel, coupe)
            c.save()
        dxf(SORTIE / f"{nom}_decoupe.dxf", P["panneaux"])
        dxf(SORTIE / f"{nom}_trait_coupe.dxf", P["panneaux"], contour=False)
        svg(SORTIE / f"{nom}_decoupe.svg", P["panneaux"])
        print(nom)


if __name__ == "__main__":
    main()
