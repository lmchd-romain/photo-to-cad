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


if __name__ == "__main__":
    out = os.path.join(M.ROOT, "renders")
    os.makedirs(out, exist_ok=True)
    for f in os.listdir(out):
        os.remove(os.path.join(out, f))
    views = []
    for el in (0, 45, 90):
        p = os.path.join(out, "vue_el%02d.png" % el)
        render(M.build(el), p, focal=(90, 20, 190), position=(1100, 820, 620), view_angle=30)
        views.append(p)
    planche(views, os.path.join(out, "planche.png"))
    # gros plans du téléphone à 0° : côté utilisateur (écran) et côté objet (objectif + accessoire)
    ph = (P.ARM_R, M.PH_YC, M.PH_ZC)
    for acc in ("magsafe", "pince"):
        s = M.build(0, acc)
        a = os.path.join(out, "telephone_%s_ecran.png" % acc)
        b = os.path.join(out, "telephone_%s_dos.png" % acc)
        render(s, a, focal=ph, position=(ph[0] + 420, ph[1] - 260, ph[2] + 160), view_angle=32, size=(900, 900))
        render(s, b, focal=ph, position=(ph[0] - 300, ph[1] - 330, ph[2] + 120), view_angle=36, size=(900, 900))
        planche([a, b], os.path.join(out, "telephone_%s.png" % acc))
        os.remove(a); os.remove(b)
    print("ok")
