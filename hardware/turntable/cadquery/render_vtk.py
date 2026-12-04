"""Rendus PNG (VTK hors écran) : python cadquery/render_vtk.py"""
import os
import sys
import tempfile

import vtk

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import model as M  # noqa: E402
import cadquery as cq  # noqa: E402

P = M.P


def render(shapes, path, focal, position, view_angle=30, size=(1400, 1200)):
    ren = vtk.vtkRenderer()
    ren.SetBackground(1, 1, 1)
    tmp = tempfile.mkdtemp()
    for name, (wp, color) in shapes.items():
        f = os.path.join(tmp, name + ".stl")
        cq.exporters.export(wp, f, tolerance=0.2, angularTolerance=0.1)
        r = vtk.vtkSTLReader(); r.SetFileName(f)
        nrm = vtk.vtkPolyDataNormals(); nrm.SetInputConnection(r.GetOutputPort()); nrm.SetFeatureAngle(35)
        m = vtk.vtkPolyDataMapper(); m.SetInputConnection(nrm.GetOutputPort())
        a = vtk.vtkActor(); a.SetMapper(m)
        pr = a.GetProperty(); pr.SetColor(*color); pr.SetAmbient(0.35); pr.SetDiffuse(0.7); pr.SetSpecular(0.1)
        ren.AddActor(a)
    win = vtk.vtkRenderWindow(); win.SetOffScreenRendering(1); win.AddRenderer(ren); win.SetSize(*size)
    cam = ren.GetActiveCamera()
    cam.SetFocalPoint(*focal); cam.SetPosition(*position); cam.SetViewUp(0, 0, 1); cam.SetViewAngle(view_angle)
    ren.LightFollowCameraOn()
    ren.ResetCameraClippingRange()
    win.Render()
    w2i = vtk.vtkWindowToImageFilter(); w2i.SetInput(win); w2i.Update()
    wr = vtk.vtkPNGWriter(); wr.SetFileName(path); wr.SetInputConnection(w2i.GetOutputPort()); wr.Write()


def planche(paths, out):
    from PIL import Image
    ims = [Image.open(p) for p in paths]
    w = sum(i.width for i in ims)
    o = Image.new("RGB", (w, ims[0].height), "white")
    x = 0
    for i in ims:
        o.paste(i, (x, 0)); x += i.width
    o.save(out)


def vue_ensemble(shapes, path, size=(1400, 1200), k=None):
    k = k if k is not None else P.ARM_R / 300.0
    render(shapes, path, focal=(90 * k, 20 * k, 190 * k), position=(1100 * k, 820 * k, 620 * k), view_angle=30, size=size)


if __name__ == "__main__":
    out = os.path.join(M.ROOT, "renders")
    os.makedirs(out, exist_ok=True)
    for f in os.listdir(out):
        os.remove(os.path.join(out, f))
    # Taille M : bras à 0, 45 et 90°
    M.set_size("M")
    views = []
    for el in (0, 45, 90):
        p = os.path.join(out, "vue_el%02d.png" % el)
        vue_ensemble(M.build(el), p)
        views.append(p)
    planche(views, os.path.join(out, "planche.png"))
    # Modularité (taille M) : base motorisée seule, puis avec le module bras
    a, b = os.path.join(out, "_base.png"), os.path.join(out, "_module.png")
    vue_ensemble(M.build(45, with_arm=False), a)
    vue_ensemble(M.build(45), b)
    planche([a, b], os.path.join(out, "modulaire.png"))
    # Gros plan de l'interface rail + connecteur (sans le module, puis avec)
    zc = P.SOCLE_H / 2
    f = (0, P.RAIL_Y + 20, zc + 10)
    c, d = os.path.join(out, "_rail.png"), os.path.join(out, "_rail_module.png")
    render(M.build(45, with_arm=False), c, focal=f, position=(260, P.RAIL_Y + 330, zc + 170), view_angle=34, size=(900, 900))
    render(M.build(45), d, focal=f, position=(260, P.RAIL_Y + 330, zc + 170), view_angle=34, size=(900, 900))
    planche([c, d], os.path.join(out, "interface_module.png"))
    for x in (a, b, c, d):
        os.remove(x)
    # Gamme S, M, L à la même échelle, bras à 45°
    gamme = []
    for size in ("S", "M", "L"):
        M.set_size(size)
        p = os.path.join(out, "_gamme_%s.png" % size)
        vue_ensemble(M.build(45), p, size=(1000, 1100), k=1.45)
        gamme.append(p)
    planche(gamme, os.path.join(out, "gamme_S_M_L.png"))
    for x in gamme:
        os.remove(x)
    # Plateau détaillé (taille M) : coupes motorisée et manuelle, dessous du plateau
    import plateau as T
    M.set_size("M")

    def coupe(version):
        sh = M.build(0, version=version, with_box=False, with_arm=False)
        cutter = cq.Workplane("XY").box(2000, 1000, 1000).translate((0, 500, 0))
        out = {}
        for name, (wp, color) in sh.items():
            if name.startswith("damier"):
                continue
            try:
                c = wp.cut(cutter)
                if c.val().isValid() and c.val().Volume() > 0.01:
                    out[name] = (c, color)
            except Exception:
                pass
        return out

    zc = P.SOCLE_H / 2
    a, b = os.path.join(out, "_coupe_mot.png"), os.path.join(out, "_coupe_man.png")
    render(coupe("motorise"), a, focal=(-10, 0, 32), position=(110, 330, 140), view_angle=30, size=(1100, 900))
    render(coupe("manuel"), b, focal=(-10, 0, 22), position=(110, 330, 130), view_angle=30, size=(1100, 900))
    planche([a, b], os.path.join(out, "plateau_coupes.png"))
    st = T.Stack("motorise")
    dessous = {k: v for k, v in T.parts("motorise").items() if k in ("plateau_tournant", "poulie_plateau", "axe", "aimants_disque", "aimant_axe")}
    c = os.path.join(out, "_dessous.png")
    render(dessous, c, focal=(0, 0, st.disc_bot - 6), position=(200, -240, st.disc_bot - 200), view_angle=30, size=(1000, 900))
    mot = {k: v for k, v in T.parts("motorise").items() if k not in ("anneau_code", "disque_mire")}
    d = os.path.join(out, "_entrainement.png")
    render(mot, d, focal=(-30, -60, 30), position=(300, -380, 260), view_angle=32, size=(1000, 900))
    planche([c, d], os.path.join(out, "plateau_dessous_entrainement.png"))
    for x in (a, b, c, d):
        os.remove(x)
    # Gros plans du téléphone (taille M, 0°) : côté utilisateur (écran) et côté objet (objectif + accessoire)
    M.set_size("M")
    ph = (P.ARM_R, M.PH_YC, M.PH_ZC)
    for acc in ("magsafe", "pince"):
        s = M.build(0, acc)
        a = os.path.join(out, "_ecran.png")
        b = os.path.join(out, "_dos.png")
        render(s, a, focal=ph, position=(ph[0] + 420, ph[1] - 260, ph[2] + 160), view_angle=32, size=(900, 900))
        render(s, b, focal=ph, position=(ph[0] - 300, ph[1] - 330, ph[2] + 120), view_angle=36, size=(900, 900))
        planche([a, b], os.path.join(out, "telephone_%s.png" % acc))
        os.remove(a); os.remove(b)
    print("ok")
