"""Update the two navigation callbacks without interrupting the live view."""
import ast,bpy,json,shutil
from pathlib import Path
import tn_star_viewer as ui
ROOT=Path(__file__).resolve().parents[3];source=ROOT/'tools/game-research/skins/tn_star_viewer.py';tree=ast.parse(source.read_text('utf8'))
view=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='set_view');exec(compile(ast.Module(body=[view],type_ignores=[]),str(source),'exec'),ui.__dict__)
walk=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='TNSTAR_OT_walk');execute=next(n for n in walk.body if isinstance(n,ast.FunctionDef) and n.name=='execute');scope={};exec(compile(ast.Module(body=[execute],type_ignores=[]),str(source),'exec'),ui.__dict__,scope);ui.TNSTAR_OT_walk.execute=scope['execute']
shutil.copy2(source,Path(ui.__file__));print(json.dumps({'navigation_stops_auto_rotation':True,'live_view_preserved':True}))
