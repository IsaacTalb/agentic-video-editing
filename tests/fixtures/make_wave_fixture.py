"""Original geometry interoperability fixture; not sourced from Humanoit."""
import json, math, struct, sys
from pathlib import Path
B=bytearray(); views=[]; access=[]
def store(vals,fmt,shape,ctype,n=1,bounds=False):
    raw=struct.pack('<'+fmt*len(vals),*vals)
    off=len(B)
    B.extend(raw); B.extend(b'\0' *((-len(B))%4))
    vi=len(views); views.append(dict(buffer=0,byteOffset=off,byteLength=len(raw)))
    o=dict(bufferView=vi,componentType=ctype,count=len(vals)//n,type=shape)
    if bounds:
        o['min']=[min(vals[i::n]) for i in range(n)]
        o['max']=[max(vals[i::n]) for i in range(n)]
    access.append(o)
    return len(access)-1
def cube(x,y,z,w,h,d,joint,mat):
    xyz=[]; norms=[]; inds=[]
    faces=[((0,0,1),[(-1,-1,1),(1,-1,1),(1,1,1),(-1,1,1)]),((0,0,-1),[(1,-1,-1),(-1,-1,-1),(-1,1,-1),(1,1,-1)]),((1,0,0),[(1,-1,1),(1,-1,-1),(1,1,-1),(1,1,1)]),((-1,0,0),[(-1,-1,-1),(-1,-1,1),(-1,1,1),(-1,1,-1)]),((0,1,0),[(-1,1,1),(1,1,1),(1,1,-1),(-1,1,-1)]),((0,-1,0),[(-1,-1,-1),(1,-1,-1),(1,-1,1),(-1,-1,1)])]
    for n,vs in faces:
        start=len(xyz)//3
        inds.extend(start+i for i in [0,1,2,0,2,3])
        for a,b,c in vs: xyz.extend([x+a*w/2,y+b*h/2,z+c*d/2]);norms.extend(n)
    return dict(attributes=dict(POSITION=store(xyz,'f','VEC3',5126,3,True),NORMAL=store(norms,'f','VEC3',5126,3),JOINTS_0=store([joint,0,0,0]*24,'B','VEC4',5121,4),WEIGHTS_0=store([1,0,0,0]*24,'f','VEC4',5126,4)), indices=store(inds,'H','SCALAR',5123), material=mat)
prim=[]
for v in [
 (0,1,0,.6,.72,.34,0,0),(0,1.63,0,.48,.43,.36,0,1),(0,1.89,0,.51,.095,.37,0,2),
 (-.12,1.69,.184,.045,.05,.022,0,2),(.12,1.69,.184,.045,.05,.022,0,2),
 (0,1.535,.184,.09,.027,.018,0,2),
 (-.45,1.02,0,.20,.59,.23,0,0),(-.45,.65,0,.17,.17,.2,0,1),
 (-.16,.35,0,.25,.62,.26,0,2),(.16,.35,0,.25,.62,.26,0,2),
 (-.16,.09,.09,.27,.16,.39,0,0),(.16,.09,.09,.27,.16,.39,0,0),
 (.509,1.25,0,.379,.17,.23,1,0),
 (.83,1.25,0,.25,.16,.19,2,0),
 (1.008,1.25,0,.14,.17,.16,2,1),
]: prim.append(cube(*v))
def inv(x,y,z):return [1,0,0,0,0,1,0,0,0,0,1,0,-x,-y,-z,1]
ibms=store(inv(0,0,0)+inv(.32,1.25,0)+inv(.705,1.25,0),'f','MAT4',5126,16)
times=[0,.6,1,1.4,1.8,2.2,2.6,3]
t=store(times,'f','SCALAR',5126,1,True)
def rot(deg):
    a=math.radians(deg)/2
    return [0,0,math.sin(a),math.cos(a)]
s=store(sum([rot(a) for a in [-65,25,25,25,25,25,25,-65]],[]),'f','VEC4',5126,4)
e=store(sum([rot(a) for a in [0,55,100,47,100,47,55,0]],[]),'f','VEC4',5126,4)
g=dict(asset=dict(version='2.0',generator='Original Studio skinned-wave interoperability fixture'),scene=0,scenes=[dict(nodes=[0,3])],nodes=[
 dict(name='Body',children=[1]),dict(name='Shoulder',translation=[.32,1.25,0],children=[2]),
 dict(name='Elbow',translation=[.385,0,0]),dict(name='Host',mesh=0,skin=0)],
 meshes=[dict(primitives=prim)],skins=[dict(joints=[0,1,2],skeleton=0,inverseBindMatrices=ibms)],
 animations=[dict(name='Wave',samplers=[dict(input=t,output=s,interpolation='LINEAR'),dict(input=t,output=e,interpolation='LINEAR')],channels=[dict(sampler=0,target=dict(node=1,path='rotation')),dict(sampler=1,target=dict(node=2,path='rotation'))])],
 materials=[dict(pbrMetallicRoughness=dict(baseColorFactor=c,metallicFactor=0,roughnessFactor=.8)) for c in [[.04,.56,.57,1],[.9,.57,.31,1],[.07,.12,.22,1]]],
 buffers=[dict(byteLength=len(B))],bufferViews=views,accessors=access)
j=json.dumps(g,separators=(',',':')).encode();j+=b' '*((-len(j))%4)
out=struct.pack('<4sII',b'glTF',2,28+len(j)+len(B))+struct.pack('<I4s',len(j),b'JSON')+j+struct.pack('<I4s',len(B),b'BIN\0')+B
Path(sys.argv[1]).write_bytes(out) if len(sys.argv) == 2 else sys.exit('Usage: make_wave_fixture.py OUTPUT.glb')
