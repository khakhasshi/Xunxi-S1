# SPDX-License-Identifier: MIT
"""Offscreen drawing of the B2 winch envelopes. Run in FreeCAD's Python."""

import FreeCAD  # noqa: F401 - register the OCCT bindings first
import MeshPart
import vtkmodules.vtkRenderingOpenGL2  # noqa: F401 - VTK render backend
from reel import OUT, layout, records
from vtkmodules.vtkCommonCore import vtkPoints
from vtkmodules.vtkCommonDataModel import vtkCellArray, vtkPolyData
from vtkmodules.vtkFiltersCore import vtkPolyDataNormals
from vtkmodules.vtkIOImage import vtkPNGWriter
from vtkmodules.vtkRenderingCore import (
    vtkActor,
    vtkPolyDataMapper,
    vtkRenderer,
    vtkRenderWindow,
    vtkWindowToImageFilter,
)


def render():
    layout()
    view = vtkRenderer()
    win = vtkRenderWindow()
    win.SetOffScreenRendering(True)
    win.SetSize(1820, 960)
    win.SetMultiSamples(4)
    win.AddRenderer(view)
    view.SetBackground(0.91, 0.945, 0.955)
    for _, _, color, shape, _ in records:
        vert, faces = MeshPart.meshFromShape(
            Shape=shape, LinearDeflection=0.16, AngularDeflection=0.16, Relative=False
        ).Topology
        pts = vtkPoints()
        triangles = vtkCellArray()
        for point in vert:
            pts.InsertNextPoint(*point)
        for triangle in faces:
            triangles.InsertNextCell(3, triangle)
        geo = vtkPolyData()
        geo.SetPoints(pts)
        geo.SetPolys(triangles)
        smooth = vtkPolyDataNormals()
        smooth.SetInputData(geo)
        smooth.SetFeatureAngle(42)
        smooth.Update()
        mapper = vtkPolyDataMapper()
        mapper.SetInputData(smooth.GetOutput())
        actor = vtkActor()
        actor.SetMapper(mapper)
        prop = actor.GetProperty()
        prop.SetColor(*(u / 255 for u in bytes.fromhex(color)))
        prop.SetAmbient(0.32)
        prop.SetDiffuse(0.77)
        prop.SetSpecular(0.27)
        prop.SetSpecularPower(40)
        view.AddActor(actor)
    cam = view.GetActiveCamera()
    cam.SetPosition(416, -1000, 632)
    cam.SetFocalPoint(161, 0, 61)
    cam.SetViewUp(0, 0, 1)
    cam.ParallelProjectionOn()
    cam.SetParallelScale(184)
    view.ResetCameraClippingRange()
    win.Render()
    image = vtkWindowToImageFilter()
    image.SetInput(win)
    image.ReadFrontBufferOff()
    image.Update()
    out = vtkPNGWriter()
    out.SetInputConnection(image.GetOutputPort())
    out.SetFileName(str(OUT / 'S1_B2_reel.png'))
    out.Write()
    win.Finalize()


if __name__ == '__main__':
    render()
