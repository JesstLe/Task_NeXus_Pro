"""Start a task-local Blender MCP addon in an isolated portable Blender process."""
import bpy
import importlib.util
import json
import os
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'artifacts/game-research/test-stars-20261103'
runtime=OUT/'blender-runtime'
os.environ['BLENDER_MCP_DISABLE_TELEMETRY']='1'
addon=runtime/'mcp-env/Lib/site-packages/blender_mcp/bundled/addon.py'
spec=importlib.util.spec_from_file_location('task_blender_mcp_addon',addon)
module=importlib.util.module_from_spec(spec);sys.modules[spec.name]=module;spec.loader.exec_module(module)
module.register()
bpy.context.scene.blendermcp_auto_start_server=False
server=module.BlenderMCPServer(host='127.0.0.1',port=9876)
server.start()
bpy.types.task_blender_mcp_server=server
(runtime/'blender-ready.json').write_text(json.dumps({'pid':os.getpid(),'version':bpy.app.version_string,'port':9876,'host':'127.0.0.1','addon':str(addon)}),'utf-8')
