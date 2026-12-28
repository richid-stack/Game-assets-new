import bpy,math,random,argparse,numpy as np
from mathutils import Vector,Matrix,noise
ap=argparse.ArgumentParser();ap.add_argument('--out');ap.add_argument('--res',type=int,default=432);ap.add_argument('--spp',type=int,default=16);ap.add_argument('--time',type=float,default=1.0);a=ap.parse_args()
bpy.ops.wm.read_factory_settings(use_empty=True);sc=bpy.context.scene;random.seed(7)
def lin(c): return tuple(((x/255)/12.92 if x/255<=.04045 else (((x/255)+.055)/1.055)**2.4) for x in c)
def mix(a,b,t): t=max(0,min(1,t));return tuple(a[i]*(1-t)+b[i]*t for i in range(3))
def sm(a,b,x): t=max(0,min(1,(x-a)/(b-a)));return t*t*(3-2*t)
def mesh(name,v,f,cols,m):
    me=bpy.data.meshes.new(name);me.from_pydata(v,[],f);me.update()
    ca=me.color_attributes.new('c','FLOAT_COLOR','POINT')
    for i,c in enumerate(cols): ca.data[i].color=(*c,1)
    for p in me.polygons:p.use_smooth=True
    me.materials.append(m);o=bpy.data.objects.new(name,me);sc.collection.objects.link(o);return o
def mat(name,rough,bscale,bstr,sss=0,coat=0,col=None,metal=0):
    m=bpy.data.materials.new(name);m.use_nodes=True;nt=m.node_tree;b=nt.nodes['Principled BSDF'];L=nt.links.new
    if col: b.inputs['Base Color'].default_value=(*col,1)
    else:
        at=nt.nodes.new('ShaderNodeAttribute');at.attribute_name='c'
        n2=nt.nodes.new('ShaderNodeTexNoise');n2.inputs['Scale'].default_value=38;n2.inputs['Detail'].default_value=5
        tc=nt.nodes.new('ShaderNodeTexCoord');L(tc.outputs['Object'],n2.inputs['Vector'])
        mr=nt.nodes.new('ShaderNodeMapRange');mr.inputs['From Min'].default_value=.35;mr.inputs['From Max'].default_value=.65;mr.inputs['To Min'].default_value=.72;mr.inputs['To Max'].default_value=1.2;L(n2.outputs['Fac'],mr.inputs['Value'])
        mu=nt.nodes.new('ShaderNodeVectorMath');mu.operation='SCALE';L(at.outputs['Color'],mu.inputs[0]);L(mr.outputs[0],mu.inputs['Scale']);L(mu.outputs[0],b.inputs['Base Color'])
    b.inputs['Roughness'].default_value=rough;b.inputs['Coat Weight'].default_value=coat;b.inputs['Metallic'].default_value=metal
    if sss: b.inputs['Subsurface Weight'].default_value=sss;b.inputs['Subsurface Radius'].default_value=(1,.7,.5);b.inputs['Subsurface Scale'].default_value=.06
    tc=nt.nodes.new('ShaderNodeTexCoord');vo=nt.nodes.new('ShaderNodeTexNoise');vo.inputs['Scale'].default_value=bscale;vo.inputs['Detail'].default_value=6;L(tc.outputs['Object'],vo.inputs['Vector'])
    bu=nt.nodes.new('ShaderNodeBump');bu.inputs['Strength'].default_value=bstr;bu.inputs['Distance'].default_value=.04;L(vo.outputs['Fac'],bu.inputs['Height']);L(bu.outputs[0],b.inputs['Normal'])
    return m
skin=mat('skin',.46,22,.8,coat=.08);flesh=mat('flesh',.42,30,.35,sss=.5,coat=.2);pulp=mat('pulp',.13,16,.7,sss=.55,coat=.9)
LEN,RAD=3.0,.72
def radius(u,v):
    s=max(0,math.sin(math.pi*min(1,u*.97+.015)))
    r=RAD*s**.6*(1-.34*sm(.55,1,u))*(1-.1*(1-sm(0,.22,u)))
    fur=(1-abs(math.sin(v*5)))**5
    return r*(1-.12*fur),fur
def pt(u,v,off=0,seed=0):
    if seed==1.0: v+=(.085*noise.noise(Vector((u*13,3*(math.cos(v)>0),0)))+.04*noise.noise(Vector((u*41,7*(math.cos(v)>0),0))))*max(0,1-abs(math.sin(v))/.4)
    r,fur=radius(u,v);p=Vector((u*LEN-LEN/2,math.cos(v)*r,math.sin(v)*r))
    w=noise.noise(Vector((p.x*6+seed,p.y*6,p.z*6)));w2=noise.noise(Vector((p.x*2.2,p.y*2.2+seed,p.z*2.2)))
    d=(.035*w+.04*w2)*math.sin(math.pi*u)**.3
    n=Vector((0,math.cos(v),math.sin(v)))
    return p+n*(d-off),fur,w,w2
def colour(u,fur,w,w2,pal):
    deep,mid,lite=pal
    c=mix(mid,lite,sm(-.1,.55,w2+w*.3));c=mix(c,deep,sm(.0,.7,noise.noise(Vector((u*5,w2*3,3.1))))*.85)
    c=mix(c,deep,fur*.75);c=mix(c,lin((70,38,16)),max(sm(.9,1,u),1-sm(0,.07,u)))
    return mix(c,lin((236,170,50)),sm(.25,.6,w)*.35)
def pod(name,pal,v0,v1,seed,hollow,NU=220,NV=260):
    V=[];C=[];F=[]
    def grid(off,inner):
        base=len(V)
        for i in range(NU+1):
            u=i/NU
            for j in range(NV+1):
                v=v0+(v1-v0)*j/NV
                p,fur,w,w2=pt(u,v,off if not inner else 0,seed)
                if inner:
                    r=math.hypot(p.y,p.z);k=max(0,r-.15*math.sin(math.pi*u)**.4)/max(r,1e-5);p.y*=k;p.z*=k
                    C.append(mix(lin((222,190,150)),lin((243,226,200)),sm(-.3,.5,w2)))
                else: C.append(colour(u,fur,w,w2,pal))
                V.append(tuple(p))
        for i in range(NU):
            for j in range(NV):
                q=base+i*(NV+1)+j;f=(q,q+NV+1,q+NV+2,q+1)
                F.append(f[::-1] if inner else f)
        return base
    o=grid(0,False)
    outer=mesh(name,V,F,C,skin)
    if not hollow: return [outer]
    V=[];C=[];F=[];grid(0,True);inner=mesh(name+'i',V,F,C,flesh)
    # cut face: outer edge -> inner edge, peel colour at the rim fading to cream
    V=[];C=[];F=[]
    for v in (v0,v1):
        base=len(V);K=6
        for i in range(NU+1):
            u=i/NU;p,fur,w,w2=pt(u,v,0,seed);r=math.hypot(p.y,p.z);k=max(0,r-.15*math.sin(math.pi*u)**.4)/max(r,1e-5);q=Vector((p.x,p.y*k,p.z*k))
            for t in range(K+1):
                s=t/K;V.append(tuple(p.lerp(q,s)))
                c=mix(colour(u,fur,w,w2,pal),lin((246,214,160)),sm(0,.25,s));c=mix(c,lin((205,128,112)),sm(.45,.7,s)*(1-sm(.75,1,s)));C.append(mix(c,lin((240,222,196)),sm(.7,1,s)))
        for i in range(NU):
            for t in range(K):
                q=base+i*(K+1)+t;f=(q,q+1,q+K+2,q+K+1);F.append(f if v==v0 else f[::-1])
    return [outer,inner,mesh(name+'r',V,F,C,flesh)]
def group(objs,M):
    for o in objs:o.matrix_world=M
def blob(name,c,rx,ry,rz,rot,m,col,seed,lump=.09,n=40):
    V=[];C=[];F=[]
    for i in range(n+1):
        th=math.pi*i/n
        for j in range(n):
            ph=2*math.pi*j/n;d=Vector((math.sin(th)*math.cos(ph),math.sin(th)*math.sin(ph),math.cos(th)))
            k=1+lump*noise.noise(d*2.6+Vector((seed,0,0)))+lump*.4*noise.noise(d*7+Vector((0,seed,0)))
            V.append((d.x*rx*k,d.y*ry*k,d.z*rz*k));C.append(mix(col[0],col[1],sm(-.4,.5,noise.noise(d*3+Vector((seed,2,1))))))
    for i in range(n):
        for j in range(n):
            q=i*n+j;F.append((q,q+n,i*n+n+(j+1)%n,i*n+(j+1)%n))
    o=mesh(name,V,F,C,m);o.matrix_world=Matrix.Translation(c)@rot;return o
def rz(a):return Matrix.Rotation(a,4,'Z')
pal=(lin((132,30,20)),lin((206,82,18)),lin((232,150,30)))
pal2=(lin((96,18,30)),lin((160,44,24)),lin((214,112,26)))
# the front pod: a lower half holding the beans and a lid that opens
T=a.time
M=Matrix.Translation((.12,-.35,.72))@rz(math.radians(62))
group(pod('half',pal,math.pi,2*math.pi,1.0,True,NV=130),M)
lid=pod('lid',pal,0,math.pi,1.0,True,NV=130)
crack=sm(.14,.4,T); q=max(0,min(1,(T-.4)/.4)); swing=q*q*(1.6-.6*q)
if T>.8: swing=1-.045*abs(math.sin((T-.8)/.14*math.pi))*max(0,1-(T-.8)/.14)
# the crack runs in from the tip: a small wedge about the stalk end
W_=Matrix.Translation((-1.5,0,0))@Matrix.Rotation(-math.radians(9)*crack*(1-swing),4,'Y')@Matrix.Translation((1.5,0,0))
H_=Matrix.Translation((0,-.72,0))@Matrix.Rotation(math.pi*swing,4,'X')@Matrix.Translation((0,.72,0))
group(lid,M@H_@W_)
white=(lin((246,200,162)),lin((255,240,218)))
for row,(ang,dz) in enumerate([(-.62,-.04),(-.2,-.02),(.2,-.02),(.62,-.04),(-.34,.13),(.05,.16),(.4,.12)]):
    n=8 if row<4 else 7
    for i in range(n):
        x=-1.0+2.0*(i+.5*(row%2))/n+random.uniform(-.04,.04);u=x/LEN+.5
        r=radius(u,-math.pi/2)[0]-.2
        p=Vector((x,math.sin(ang)*r*.95,-math.cos(ang)*r*.72+.12+dz))
        p+=Vector((0,random.uniform(-.035,.035),random.uniform(-.03,.03)));k=random.uniform(.86,1.18)
        blob('b',M@p,.205*k,.132*k,.115*k,rz(math.radians(62)+random.uniform(-.25,.25))@Matrix.Rotation(random.uniform(-.3,.3),4,'Y'),pulp,white,row*9+i,.2)
# whole pod behind
group(pod('whole',pal2,0,2*math.pi,5.0,False),Matrix.Translation((-.45,1.62,.68))@rz(math.radians(18))@Matrix.Rotation(.5,4,'X'))
# loose beans
dry=mat('bean',.45,26,.8,coat=.15)
brown=(lin((88,44,24)),lin((150,88,48)))
for i,(x,y) in enumerate([(-.95,-1.15),(-.7,-1.55),(-1.15,-.55),(1.15,.85),(.1,-2.4),(-.2,-1.95),(1.3,1.35),(-1.25,.3),(.35,-2.2)]):
    blob('d',(x,y,.09),.17,.115,.085,rz(random.uniform(0,6.3)),dry,brown,40+i,.1,30)
# dark slate slab
N=300;V=[];C=[];F=[]
for j in range(N+1):
    for i in range(N+1):
        x=-6+12*i/N;y=-6+12*j/N
        h=.04*noise.fractal(Vector((x*.9,y*.9,0)),1,2,5)
        V.append((x,y,h-.02));C.append(mix(lin((20,17,16)),lin((48,40,36)),sm(-.6,.8,noise.fractal(Vector((x*1.7,y*.5,4)),1,2,4))))
for j in range(N):
    for i in range(N):
        q=j*(N+1)+i;F.append((q,q+1,q+N+2,q+N+1))
mesh('slab',V,F,C,mat('slate',.38,9,.5))
gold=mat('gold',.25,30,.1,col=(1,.66,.25),metal=1)
for i in range(240):
    x,y=random.gauss(0,1.1),random.gauss(-.6,1.2);s=random.uniform(.005,.018)
    V=[(math.cos(k*1.256+random.random())*s,math.sin(k*1.256+random.random())*s,0) for k in range(5)]
    o=mesh('g',V,[tuple(range(5))],[(1,1,1)]*5,gold);o.location=(x,y,.035+.04*noise.fractal(Vector((x*.9,y*.9,0)),1,2,5)-.02)
wd=bpy.data.worlds.new('w');sc.world=wd;wd.use_nodes=True;bg=wd.node_tree.nodes['Background'];bg.inputs[0].default_value=(.015,.01,.008,1)
def area(loc,sx,sy,pw,col,tgt=(0,0,.4)):
    l=bpy.data.lights.new('a','AREA');l.shape='RECTANGLE';l.size=sx;l.size_y=sy;l.energy=pw;l.color=col
    o=bpy.data.objects.new('a',l);sc.collection.objects.link(o);o.location=loc;o.rotation_euler=(Vector(tgt)-Vector(loc)).to_track_quat('-Z','Y').to_euler();o.visible_camera=False
area((-3.6,.4,2.6),1.2,2.5,210,(1,.83,.63))
area((3.0,2.6,2.0),.4,3.0,160,(1,.6,.32))
area((1.8,-2.6,3.6),2.5,2.5,55,(1,.9,.8))
area((-.5,4.0,2.2),3,.4,90,(1,.72,.45))
cam=bpy.data.cameras.new('c');cam.lens=70;co=bpy.data.objects.new('c',cam);sc.collection.objects.link(co);sc.camera=co
k=sm(.3,.9,T)
tgt=Vector((-.05,.05,.3)).lerp(Vector((.72,-.28,.3)),k);co.location=tgt+(Vector((0,-5.0,7.2))-Vector((-.05,.05,.3)))*(.96+.04*sm(0,.3,T)+.25*k);co.rotation_euler=(tgt-co.location).to_track_quat('-Z','Y').to_euler()
cam.dof.use_dof=True;cam.dof.focus_distance=(Vector((0,-.35,.7))-co.location).length;cam.dof.aperture_fstop=.55
sc.render.engine='CYCLES';sc.cycles.samples=a.spp;sc.cycles.use_denoising=True;sc.cycles.use_adaptive_sampling=True
sc.render.resolution_x=a.res;sc.render.resolution_y=int(a.res*16/9);sc.view_settings.view_transform='AgX';sc.view_settings.look='AgX - Medium High Contrast'
sc.render.filepath=a.out;bpy.ops.render.render(write_still=True)
