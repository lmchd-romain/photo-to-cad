"""Rendus PNG du module lumière : python cadquery/render_lumiere.py"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(HERE)), "turntable", "cadquery"))
import lumiere as LU  # noqa: E402
import render_vtk as R  # noqa: E402

L = LU.L
T = LU.T


def carte_azimuts(path):
    """Vue de dessus : direction de chaque spot vue de l'objet (azimut, élévation)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(6.4, 6.4), subplot_kw={"projection": "polar"})
    ax.set_theta_zero_location("E")
    ax.set_rlim(90, 0)
    ax.set_rticks([0, 30, 60, 90])
    ax.set_yticklabels(["0°", "30°", "60°", "90°"], fontsize=8, color="#666")
    for sid, rang, _, _, el, az in LU.geometrie():
        c = "#d9822b" if rang == "haute" else "#2b6cb0"
        ax.plot(math.radians(az), el, "o", ms=11, color=c)
        ax.annotate(sid, (math.radians(az), el), textcoords="offset points", xytext=(9, 6), fontsize=10)
    ax.annotate("caméra (+X)", (0, 85), fontsize=9, color="#444", ha="center")
    ax.set_title("Directions des spots vues de l'objet\n(rayon = élévation, orange = rangée haute, bleu = rasante)", fontsize=10)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


if __name__ == "__main__":
    LU.set_size("M")
    out = os.path.join(LU.ROOT, "renders")
    os.makedirs(out, exist_ok=True)
    for f in os.listdir(out):
        os.remove(os.path.join(out, f))
    vues = []
    for el in (0, 45, 90):
        p = os.path.join(out, "vue_el%02d.png" % el)
        R.render(LU.build(el), p, focal=(40, 20, 170), position=(950, 760, 640), view_angle=32)
        vues.append(p)
    R.planche(vues, os.path.join(out, "planche.png"))
    # vue de l'intérieur de la boîte, sans le bras, pour lire corniches, spots, palets et mât
    s = {k: v for k, v in LU.build(30).items() if k not in ("bras", "telephone", "ecran", "objectif", "accessoire_magsafe", "bandeau_bras")}
    R.render(s, os.path.join(out, "interieur.png"), focal=(-20, -10, 140), position=(520, 330, 520), view_angle=48, size=(1400, 1100))
    # gros plan du coin des corniches vu de l'intérieur, par en dessous : lèvres, plaques opales, spots
    garde = ("corniche_arriere", "corniche_cote", "diffuseur_arriere", "diffuseur_cote", "spots", "leds", "rubans_cob",
             "mur_arriere", "damier_mur_arriere", "mur_cote", "damier_mur_cote")
    s = {k: v for k, v in LU.build(30).items() if k in garde}
    R.render(s, os.path.join(out, "corniche.png"), focal=(-75, -95, 255), position=(160, 60, 150), view_angle=42, size=(1100, 850))
    carte_azimuts(os.path.join(out, "azimuts.png"))
    # gamme S, M, L : même vue intérieure, à l'échelle de chaque taille
    vues = []
    for t in ("S", "M", "L"):
        LU.set_size(t)
        k = T.FLOOR_X / 240.0
        sh = {n: v for n, v in LU.build(30).items() if n not in ("bras", "telephone", "ecran", "objectif", "accessoire_magsafe", "bandeau_bras")}
        p = os.path.join(out, "gamme_%s.png" % t)
        R.render(sh, p, focal=(-20 * k, -10 * k, 150 * k), position=(560 * k, 360 * k, 560 * k), view_angle=48, size=(900, 800))
        vues.append(p)
    R.planche(vues, os.path.join(out, "gamme_S_M_L.png"))
    for p in vues:
        os.remove(p)
    LU.set_size("M")
    print("ok")
