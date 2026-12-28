# Molten chocolate: a coiling stream folding into a pool. Heightfield + tube, fused by voxel remesh.
import bpy,bmesh,math,random,argparse,numpy as np
from mathutils import Vector,noise
ap=argparse.ArgumentParser();ap.add_argument('--out');ap.add_argument('--res',type=int,default=540);ap.add_argument('--spp',type=int,default=24);ap.add_argument('--time',type=float,default=1.0);a=ap.parse_args()
bpy.ops.wm.read_factory_settings(use_empty=True);sc=bpy.context.scene;random.seed(4)
NOW=a.time*4.6;S0=.55; W=2*math.pi*.9
def coil(s):  # where the thread lands at moment s
    r=.33+.10*math.sin(s*1.7)
    return (r*math.cos(W*s)+.12*math.sin(s*.9), r*math.sin(W*s)+.09*math.cos(s*.7))
# pool: each landed bit leaves a ridge that slumps and spreads with age
N=760;E_=6.0;xs=np.linspace(-E_,E_,N);X,Y=np.meshgrid(xs,xs);H=np.zeros_like(X)
ds=.012
for s in np.arange(max(S0,NOW-4.5),NOW,ds):
    age=NOW-s;cx,cy=coil(s);sig=.042+.042*math.sqrt(age);amp=.042*math.exp(-age/1.7)*(.045/sig)**.7
    i0,i1=np.searchsorted(xs,[cx-3.5*sig,cx+3.5*sig]);j0,j1=np.searchsorted(xs,[cy-3.5*sig,cy+3.5*sig])
    H[j0:j1,i0:i1]+=amp*np.exp(-((X[j0:j1,i0:i1]-cx)**2+(Y[j0:j1,i0:i1]-cy)**2)/(2*sig*sig))
H=.36*np.tanh(H/.36)
cx0,cy0=coil(max(NOW,S0));H+=.07*min(1,max(0,NOW-S0)*2)*np.exp(-((X-cx0)**2+(Y-cy0)**2)/(2*.085**2));R=np.hypot(X,Y);H+=.07*np.exp(-R**2/.9)+.004*np.sin(R*9-NOW*5)*np.exp(-R/1.2)+(.018*np.sin(R*11-(NOW-S0)*9)*np.exp(-(R-(NOW-S0)*.9)**2/.12)*math.exp(-(NOW-S0)) if NOW>S0 else 0)
verts=[(float(X[j,i]),float(Y[j,i]),float(H[j,i])) for j in range(N) for i in range(N)]
faces=[(j*N+i,j*N+i+1,(j+1)*N+i+1,(j+1)*N+i) for j in range(N-1) for i in range(N-1)]
def obj(name,v,f,m=None):
    me=bpy.data.meshes.new(name);me.from_pydata(v,[],f);me.update()
    for p in me.polygons:p.use_smooth=True
    o=bpy.data.objects.new(name,me);sc.collection.objects.link(o)
    if m:me.materials.append(m)
    return o
def mat(name,col,rough,metal=0,coat=0,sss=0):
    m=bpy.data.materials.new(name);m.use_nodes=True;b=m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value=(*col,1);b.inputs['Roughness'].default_value=rough;b.inputs['Metallic'].default_value=metal
    b.inputs['Coat Weight'].default_value=coat
    if sss:
        b.inputs['Subsurface Weight'].default_value=sss;b.inputs['Subsurface Radius'].default_value=(1,.4,.2);b.inputs['Subsurface Scale'].default_value=.03
    return m
choc=mat('choc',(.075,.022,.008),.17,coat=.35,sss=.4)
obj('pool',verts,faces,choc)
# the thread: falls from the spout, bends into the coil
top=Vector((.05,0,4.2));cx,cy=coil(max(NOW,S0));end=Vector((cx,cy,float(H[np.searchsorted(xs,cy),np.searchsorted(xs,cx)])-.14))
M=110;path=[]
for k in range(M+1):
    u=k/M;z=top.z+(end.z-top.z)*u
    q=max(0,(u-.62)/.38);q=q*q*(3-2*q)
    wx,wy=coil(max(S0,NOW-(1-u)*.55))
    p=Vector((top.x*(1-q)+wx*q+.018*math.sin(u*9-NOW*7),top.y*(1-q)+wy*q,z));path.append(p)
fall=min(1,(NOW/S0))**2
if fall<1:
    tipz=top.z+(end.z-top.z)*(.12+.88*fall); path=[p for p in path if p.z>=tipz]
def tube(path,rad,seg=28):
    v=[];f=[]
    for k,p in enumerate(path):
        t=(path[min(k+1,len(path)-1)]-path[max(k-1,0)]).normalized();s=t.orthogonal().normalized() if k==0 else (s-t*s.dot(t)).normalized();b=t.cross(s)
        for i in range(seg):
            an=i/seg*6.2832;v.append(tuple(p+(s*math.cos(an)+b*math.sin(an))*rad(k/(len(path)-1))))
    for k in range(len(path)-1):
        for i in range(seg):f.append((k*seg+i,k*seg+(i+1)%seg,(k+1)*seg+(i+1)%seg,(k+1)*seg+i))
    f.append(tuple(range(seg))[::-1]);f.append(tuple(range((len(path)-1)*seg,len(path)*seg)))
    return v,f
v,f=tube(path,lambda u:.17-.07*min(1,u*1.7)+.012*math.sin(u*31-NOW*11)*u+(.05 if fall>=1 else .06*math.sin(math.pi*min(1,max(0,u-.86)/.14)*.85))*max(0,u-.86)/.14*(1 if fall>=1 else 3))
st=obj('stream',v,f,choc)
rm=st.modifiers.new('r','REMESH');rm.mode='VOXEL';rm.voxel_size=.012;rm.use_smooth_shade=True
# gold flakes resting and drifting
gold=mat('gold',(1.0,.66,.25),.22,metal=1)
for i in range(320):
    r=.55+abs(random.gauss(0,.9));an=random.uniform(0,6.28);x,y=r*math.cos(an),r*math.sin(an)
    z=float(H[np.searchsorted(xs,y),np.searchsorted(xs,x)])+.006 if i<260 else random.uniform(.2,2.6)
    s=random.uniform(.006,.022)
    if i>=260: z-=NOW*(.04+.05*random.random())
    else: random.random()
    pts=[(math.cos(j*1.256+random.random())*s*random.uniform(.5,1),math.sin(j*1.256+random.random())*s*random.uniform(.5,1),random.uniform(-.2,.2)*s) for j in range(5)]
    o=obj('g%d'%i,pts,[tuple(range(5))],gold);o.location=(x,y,z)
    if i>=260:o.rotation_euler=[random.uniform(0,6) for _ in range(3)]
# studio: long soft strips make the gloss read
wd=bpy.data.worlds.new('w');sc.world=wd;wd.use_nodes=True;bg=wd.node_tree.nodes['Background'];bg.inputs[0].default_value=(.012,.006,.004,1)
def area(loc,size,sy,power,col,tgt=(0,0,.2),vis=False):
    l=bpy.data.lights.new('a','AREA');l.shape='RECTANGLE';l.size=size;l.size_y=sy;l.energy=power;l.color=col
    l.use_nodes=True;nt=l.node_tree;em=nt.nodes['Emission'];fo=nt.nodes.new('ShaderNodeLightFalloff');l.cycles.is_portal=False
    nt.nodes.remove(fo)
    # feathered softbox: bright centre fading to nothing at the edges
    ge=nt.nodes.new('ShaderNodeNewGeometry');sp=nt.nodes.new('ShaderNodeSeparateXYZ');nt.links.new(ge.outputs['Parametric'],sp.inputs[0])
    def mm(op,x,y=None):
        n=nt.nodes.new('ShaderNodeMath');n.operation=op
        for i,v in enumerate([x,y]):
            if isinstance(v,(int,float)):n.inputs[i].default_value=v
            elif v is not None:nt.links.new(v,n.inputs[i])
        return n.outputs[0]
    g=mm('MULTIPLY',mm('SINE',mm('MULTIPLY',sp.outputs[0],math.pi)),mm('SINE',mm('MULTIPLY',sp.outputs[1],math.pi)))
    nt.links.new(mm('MULTIPLY',mm('POWER',g,1.6),3.2),em.inputs['Strength'])
    o=bpy.data.objects.new('a',l);sc.collection.objects.link(o);o.location=loc;o.rotation_euler=(Vector(tgt)-Vector(loc)).to_track_quat('-Z','Y').to_euler();o.visible_camera=vis
area((-3.5,1.0,2.4),.4,6,160,(1,.74,.48))
area((3.2,1.8,2.2),.5,5,90,(1,.9,.78))
area((-1.6,4.2,2.3),3.2,1.4,62,(1,.62,.3))
area((2.2,3.6,3.4),1.2,3.2,55,(1,.85,.65))
area((.5,-1.0,5),2.5,2.5,45,(1,.93,.86))
area((-2.5,-2.0,1.4),.6,2.4,25,(1,.6,.35))
cam=bpy.data.cameras.new('c');cam.lens=62;co=bpy.data.objects.new('c',cam);sc.collection.objects.link(co);sc.camera=co
co.location=(0,-4.9,4.1);tgt=Vector((0,0,.62));co.rotation_euler=(tgt-co.location).to_track_quat('-Z','Y').to_euler()
cam.dof.use_dof=True;cam.dof.focus_distance=(Vector((0,-.3,.2))-co.location).length;cam.dof.aperture_fstop=.45
sc.render.engine='CYCLES';sc.cycles.samples=a.spp;sc.cycles.use_denoising=True;sc.cycles.use_adaptive_sampling=True
sc.render.resolution_x=a.res;sc.render.resolution_y=int(a.res*16/9);sc.view_settings.view_transform='AgX';sc.view_settings.look='AgX - Medium High Contrast'
sc.render.filepath=a.out;bpy.ops.render.render(write_still=True)
