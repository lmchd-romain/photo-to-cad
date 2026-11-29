"""Rendu propre (z-buffer) avec VTK hors écran : python cadquery/render_vtk.py"""
import os
import sys
import tempfile

import vtk

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import model as M  # noqa: E402
import cadquery as cq  # noqa: E402


def render(elevation, path, cam_az=-25, cam_el=20):
    shapes = M.build(elevation)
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
        a.GetProperty().SetColor(*color)
        a.GetProperty().SetSpecular(0.1); a.GetProperty().SetAmbient(0.35); a.GetProperty().SetDiffuse(0.7)
        ren.AddActor(a)
    # silhouette du plateau pour la lisibilité
    win = vtk.vtkRenderWindow(); win.SetOffScreenRendering(1); win.AddRenderer(ren); win.SetSize(1400, 1200)
    cam = ren.GetActiveCamera()
    cam.SetFocalPoint(110, -40, 220)
    cam.SetPosition(90, 1400, 170); cam.SetViewUp(0, 0, 1)
    cam.Azimuth(cam_az); cam.Elevation(cam_el)
    cam.SetViewAngle(27)
    ren.ResetCameraClippingRange()
    ren.LightFollowCameraOn()
    win.Render()
    w2i = vtk.vtkWindowToImageFilter(); w2i.SetInput(win); w2i.Update()
    wr = vtk.vtkPNGWriter(); wr.SetFileName(path); wr.SetInputConnection(w2i.GetOutputPort()); wr.Write()


if __name__ == "__main__":
    out = os.path.join(M.ROOT, "renders")
    os.makedirs(out, exist_ok=True)
    for el in (0, 45, 90):
        render(el, os.path.join(out, "vue_el%02d.png" % el))
    print("ok")
