// Standalone, windowless D3D11 WARP runner. Never loads game DLLs or processes.
#include <d3d11.h>
#include <d3dcompiler.h>
#include <wrl/client.h>
#include <filesystem>
#include <fstream>
#include <vector>
#include <stdexcept>
#include <iostream>
#include <string>
#include <cstring>
using Microsoft::WRL::ComPtr;
namespace fs = std::filesystem;
static void check(HRESULT hr, const char* what) {
    if (FAILED(hr)) { std::cerr << what << " HRESULT=0x" << std::hex << hr << "\n"; throw std::runtime_error(what); }
}
static std::vector<char> read(const fs::path& p) {
    std::ifstream f(p, std::ios::binary); if (!f) throw std::runtime_error("missing input file");
    return std::vector<char>(std::istreambuf_iterator<char>(f), {});
}
int wmain(int argc, wchar_t** argv) {
    try {
        if (argc != 5) throw std::runtime_error("usage: runner shader.dxbc input-directory output.raw size");
        fs::path shaderPath=argv[1], dir=argv[2], output=argv[3]; UINT size=std::stoul(argv[4]);
        if (size<1 || size>2048) throw std::runtime_error("invalid render size");
        ComPtr<ID3D11Device> device; ComPtr<ID3D11DeviceContext> context; D3D_FEATURE_LEVEL level;
        check(D3D11CreateDevice(nullptr,D3D_DRIVER_TYPE_WARP,nullptr,0,nullptr,0,D3D11_SDK_VERSION,&device,&level,&context),"create WARP");
        bool eye=shaderPath.filename().wstring().find(L"eye-uv")!=std::wstring::npos;
        const char* source=eye?R"(
cbuffer ProbeView:register(b7){float4 testView;};
struct V {float4 p:SV_POSITION;float4 uv:TEXCOORD0;float4 n:TEXCOORD1;float4 t:TEXCOORD2;
float4 b:TEXCOORD3;float4 x:TEXCOORD4;float4 y:TEXCOORD5;float side:TEXCOORD6;float3 bent:TEXCOORD7;};
V main(uint i:SV_VertexID){V o=(V)0;float2 u=float2((i<<1)&2,i&2);
o.p=float4(u*float2(2,-2)+float2(-1,1),0,1);o.uv=float4(u,0,0);
o.n=float4(0,0,1,testView.x);o.t=float4(1,0,0,testView.y);o.b=float4(0,1,0,testView.z);
o.side=testView.w;o.bent=float3(0,0,1);return o;})":R"(
struct V { float4 p:SV_POSITION; float2 uv:TEXCOORD0; float3 n:TEXCOORD1;
float3 t:TEXCOORD2; float3 b:TEXCOORD3; float4 x:TEXCOORD4; float4 y:TEXCOORD5;
float4 a:COLOR0; float4 c:COLOR1; float4 d:COLOR2; };
V main(uint i:SV_VertexID) { V o=(V)0; float2 u=float2((i<<1)&2,i&2);
o.p=float4(u*float2(2,-2)+float2(-1,1),0,1);o.uv=u;
o.n=float3(0,0,1);o.t=float3(1,0,0);o.b=float3(0,1,0);return o; })";
        ComPtr<ID3DBlob> code,error; HRESULT hr=D3DCompile(source,strlen(source),"offline-vs",nullptr,nullptr,"main","vs_5_0",0,0,&code,&error);
        if(FAILED(hr)&&error)std::cerr<<(char*)error->GetBufferPointer();check(hr,"compile test vertex shader");
        ComPtr<ID3D11VertexShader> vs; check(device->CreateVertexShader(code->GetBufferPointer(),code->GetBufferSize(),nullptr,&vs),"create VS");
        auto bytes=read(shaderPath);ComPtr<ID3D11PixelShader> ps;
        check(device->CreatePixelShader(bytes.data(),bytes.size(),nullptr,&ps),"create native shader slice");
        D3D11_TEXTURE2D_DESC td={};td.Width=td.Height=size;td.MipLevels=td.ArraySize=1;
        td.Format=DXGI_FORMAT_R32G32B32A32_FLOAT;td.SampleDesc.Count=1;td.Usage=D3D11_USAGE_DEFAULT;td.BindFlags=D3D11_BIND_RENDER_TARGET;
        ComPtr<ID3D11Texture2D> target;check(device->CreateTexture2D(&td,nullptr,&target),"target");
        ComPtr<ID3D11RenderTargetView> rtv;check(device->CreateRenderTargetView(target.Get(),nullptr,&rtv),"RTV");
        D3D11_VIEWPORT viewport={0,0,(FLOAT)size,(FLOAT)size,0,1};context->RSSetViewports(1,&viewport);
        D3D11_RASTERIZER_DESC rd={};rd.FillMode=D3D11_FILL_SOLID;rd.CullMode=D3D11_CULL_NONE;rd.DepthClipEnable=TRUE;
        ComPtr<ID3D11RasterizerState> raster;check(device->CreateRasterizerState(&rd,&raster),"rasterizer");context->RSSetState(raster.Get());
        std::vector<ComPtr<ID3D11Buffer>> buffers;std::vector<ComPtr<ID3D11Texture2D>> textures;
        std::vector<ComPtr<ID3D11ShaderResourceView>> views;
        if(eye){
            auto b=read(dir/"test-view.bin");if(b.size()!=16)throw std::runtime_error("view must be float4");
            D3D11_BUFFER_DESC bd={};bd.ByteWidth=16;bd.Usage=D3D11_USAGE_IMMUTABLE;bd.BindFlags=D3D11_BIND_CONSTANT_BUFFER;
            D3D11_SUBRESOURCE_DATA data={};data.pSysMem=b.data();ComPtr<ID3D11Buffer> buffer;
            check(device->CreateBuffer(&bd,&data,&buffer),"test view");auto ptr=buffer.Get();context->VSSetConstantBuffers(7,1,&ptr);buffers.push_back(buffer);
        }
        for(UINT i=0;i<7;i++) {
            auto p=dir/("cb"+std::to_string(i)+".bin");if(!fs::exists(p))continue;auto b=read(p);
            D3D11_BUFFER_DESC bd={};bd.ByteWidth=(UINT)b.size();bd.Usage=D3D11_USAGE_IMMUTABLE;bd.BindFlags=D3D11_BIND_CONSTANT_BUFFER;
            D3D11_SUBRESOURCE_DATA data={};data.pSysMem=b.data();ComPtr<ID3D11Buffer> buffer;
            check(device->CreateBuffer(&bd,&data,&buffer),"constant buffer");auto ptr=buffer.Get();context->PSSetConstantBuffers(i,1,&ptr);buffers.push_back(buffer);
        }
        for(UINT i=0;i<22;i++) {
            auto p=dir/("t"+std::to_string(i)+".rgba32");if(!fs::exists(p))continue;auto b=read(p);
            if(b.size()<8)throw std::runtime_error("short texture");UINT w=*(UINT*)b.data(),h=*(UINT*)(b.data()+4);
            if(!w||!h||w>4096||h>4096||b.size()!=8ull+16ull*w*h)throw std::runtime_error("invalid texture");
            D3D11_TEXTURE2D_DESC tx={};tx.Width=w;tx.Height=h;tx.MipLevels=tx.ArraySize=1;tx.Format=DXGI_FORMAT_R32G32B32A32_FLOAT;
            tx.SampleDesc.Count=1;tx.Usage=D3D11_USAGE_IMMUTABLE;tx.BindFlags=D3D11_BIND_SHADER_RESOURCE;
            D3D11_SUBRESOURCE_DATA data={};data.pSysMem=b.data()+8;data.SysMemPitch=w*16;
            ComPtr<ID3D11Texture2D> texture;check(device->CreateTexture2D(&tx,&data,&texture),"input texture");
            ComPtr<ID3D11ShaderResourceView> view;check(device->CreateShaderResourceView(texture.Get(),nullptr,&view),"SRV");
            auto ptr=view.Get();context->PSSetShaderResources(i,1,&ptr);textures.push_back(texture);views.push_back(view);
        }
        D3D11_SAMPLER_DESC sd={};sd.Filter=D3D11_FILTER_MIN_MAG_MIP_LINEAR;sd.AddressU=sd.AddressV=sd.AddressW=D3D11_TEXTURE_ADDRESS_CLAMP;
        sd.MaxLOD=D3D11_FLOAT32_MAX;ComPtr<ID3D11SamplerState> sampler;check(device->CreateSamplerState(&sd,&sampler),"sampler");
        for(UINT i=0;i<7;i++){auto ptr=sampler.Get();context->PSSetSamplers(i,1,&ptr);}
        auto renderTarget=rtv.Get();context->OMSetRenderTargets(1,&renderTarget,nullptr);
        context->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);context->VSSetShader(vs.Get(),nullptr,0);context->PSSetShader(ps.Get(),nullptr,0);context->Draw(3,0);
        td.Usage=D3D11_USAGE_STAGING;td.BindFlags=0;td.CPUAccessFlags=D3D11_CPU_ACCESS_READ;
        ComPtr<ID3D11Texture2D> staging;check(device->CreateTexture2D(&td,nullptr,&staging),"readback");context->CopyResource(staging.Get(),target.Get());
        D3D11_MAPPED_SUBRESOURCE mapped={};check(context->Map(staging.Get(),0,D3D11_MAP_READ,0,&mapped),"map readback");
        std::ofstream f(output,std::ios::binary);for(UINT y=0;y<size;y++)f.write((char*)mapped.pData+y*mapped.RowPitch,size*16);f.close();context->Unmap(staging.Get(),0);
        if(!f)throw std::runtime_error("write failed");std::cout<<"NATIVE_DXBC_SLICE_RENDERED WARP "<<size<<"x"<<size<<"\n";return 0;
    } catch(const std::exception& e) {std::cerr<<e.what()<<"\n";return 1;}
}
