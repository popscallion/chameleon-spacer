"""Write out/spacer.step from out/spacer.stl: the mesh's triangles sewn into one closed solid, for services that
take machining jobs only as STEP. It is faceted (every triangle is a face), not a smooth B-rep: good enough to price
a job and for printing services, and a machinist's CAM can work from it, but curved faces stay faceted at the mesh's
1 degree / 0.1 mm resolution. About 60 MB, so it is made on demand (`make step`) and not kept in git; merging the
flat triangles into faces (OCC's UnifySameDomain) left an invalid solid and still 32 MB, since the curved end holds
most of the triangles. A smooth STEP needs the part drawn in a B-rep kernel.

Run:  uv run --python 3.12 --with cadquery-ocp==7.9.3.1.1 python tools/to_step.py
"""
import pathlib, sys
from OCP.StlAPI import StlAPI_Reader
from OCP.TopoDS import TopoDS_Shape, TopoDS
from OCP.BRepBuilderAPI import BRepBuilderAPI_Sewing, BRepBuilderAPI_MakeSolid
from OCP.TopAbs import TopAbs_SHELL
from OCP.TopExp import TopExp_Explorer
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.GProp import GProp_GProps
from OCP.BRepGProp import BRepGProp
from OCP.STEPControl import STEPControl_Writer, STEPControl_AsIs
from OCP.Interface import Interface_Static
from OCP.IFSelect import IFSelect_RetDone

ROOT = pathlib.Path(__file__).resolve().parent.parent
src, dst = ROOT / "out" / "spacer.stl", ROOT / "out" / "spacer.step"
shape = TopoDS_Shape()
if not StlAPI_Reader().Read(shape, str(src)):
    sys.exit(f"could not read {src}")
sew = BRepBuilderAPI_Sewing(1e-4)
sew.Add(shape)
sew.Perform()
sewn = sew.SewedShape()
exp = TopExp_Explorer(sewn, TopAbs_SHELL)
maker = BRepBuilderAPI_MakeSolid()
shells = 0
while exp.More():
    maker.Add(TopoDS.Shell_s(exp.Current()))
    shells += 1
    exp.Next()
solid = maker.Solid()
props = GProp_GProps()
BRepGProp.VolumeProperties_s(solid, props)
valid = BRepCheck_Analyzer(solid).IsValid()
if shells != 1 or not valid or props.Mass() <= 0:      # judged before it is written, so a bad solid leaves no file
    sys.exit(f"the STEP solid is not one valid closed shell: {shells} shell(s), volume {props.Mass():.1f} mm3, valid {valid}")
Interface_Static.SetCVal_s("write.step.unit", "MM")
w = STEPControl_Writer()
w.Transfer(solid, STEPControl_AsIs)
if w.Write(str(dst)) != IFSelect_RetDone:
    sys.exit("STEP write failed")
print(f"{dst.name}: {shells} shell(s), volume {props.Mass():.1f} mm3, valid {valid}, {dst.stat().st_size // 1024} kB")
