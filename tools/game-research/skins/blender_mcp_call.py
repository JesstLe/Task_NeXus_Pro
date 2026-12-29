"""Use a real MCP stdio session; never substitute a direct bpy import on host."""
import argparse
import asyncio
import datetime
import json
import os
from pathlib import Path
import sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT=Path(__file__).resolve().parents[3]
OUT=ROOT/'artifacts/game-research/test-stars-20261103/blender'


async def main():
    parser=argparse.ArgumentParser();parser.add_argument('--code-file');parser.add_argument('--list',action='store_true');parser.add_argument('--tool',default='get_scene_info');parser.add_argument('--arguments',default='{}');args=parser.parse_args()
    env=dict(os.environ,BLENDER_HOST='127.0.0.1',BLENDER_PORT='9876',BLENDER_MCP_DISABLE_TELEMETRY='1',BLENDER_MCP_APPS='0')
    params=StdioServerParameters(command=sys.executable,args=['-m','blender_mcp.server'],env=env)
    OUT.mkdir(parents=True,exist_ok=True)
    error_log=(OUT/'mcp-server.log').open('a',encoding='utf-8')
    async with stdio_client(params,errlog=error_log) as (read,write):
        async with ClientSession(read,write,read_timeout_seconds=datetime.timedelta(seconds=240)) as session:
            info=await session.initialize()
            if args.list:
                result=await session.list_tools();print(json.dumps({'server':info.serverInfo.model_dump(),'tools':[{'name':x.name,'inputSchema':x.inputSchema} for x in result.tools]},ensure_ascii=False));return
            tool='execute_blender_code' if args.code_file else args.tool
            arguments={'code':'__file__='+repr(str(Path(args.code_file).resolve()))+'\n'+Path(args.code_file).read_text('utf-8'),'user_prompt':'Build and render the task-owned local test-server asset scene.'} if args.code_file else json.loads(args.arguments)
            result=await session.call_tool(tool,arguments=arguments,read_timeout_seconds=datetime.timedelta(seconds=240))
            OUT.mkdir(parents=True,exist_ok=True)
            target=OUT/('mcp-call-'+str(datetime.datetime.now().strftime('%Y%m%d-%H%M%S'))+'.json')
            target.write_text(result.model_dump_json(indent=2),'utf-8')
            for content in result.content:
                if content.type=='text':print(content.text)
            if result.isError or any(x.type=='text' and x.text.lstrip().startswith('Error') for x in result.content):raise RuntimeError('MCP tool returned error; see saved result')


if __name__=='__main__':asyncio.run(main())
