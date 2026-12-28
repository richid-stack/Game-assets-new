import bpy, bmesh, math, random, sys, argparse
from mathutils import Vector, Matrix, noise
ap=argparse.ArgumentParser(); ap.add_argument('--out',default='f.png'); ap.add_argument('--res',type=int,default=360)
ap.add_argument('--spp',type=int,default=32); ap.add_argument('--open',type=float,default=.72); ap.add_argument('--shot',default='hero'); ap.add_argument('--time',type=float,default=None)
a=ap.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else sys.argv[1:])
random.seed(4); OPEN=a.open; import os; ENV=os.environ.get('SKY','/home/claude/bloom/assets/sky/small_harbour_sunset_2k.hdr')
bpy.ops.wm.read_factory_settings(use_empty=True); sc=bpy.context.scene
def lin(h): 
    c=[int(h[i:i+2],16)/255 for i in (0,2,4)]; return tuple((x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4) for x in c)+(1,)
def mat(name):
    m=bpy.data.materials.new(name); m.use_nodes=True; nt=m.node_tree; nt.nodes.clear()
    out=nt.nodes.new('ShaderNodeOutputMaterial'); return m,nt,out
def N(nt,t,**kw):
    n=nt.nodes.new(t)
    for k,v in kw.items():
        if k in n.inputs: n.inputs[k].default_value=v
        else: setattr(n,k,v)
    return n
def bsdf(nt,color,rough=.5,metal=0,**kw):
    b=nt.nodes.new('ShaderNodeBsdfPrincipled'); b.inputs['Base Color'].default_value=color; b.inputs['Roughness'].default_value=rough; b.inputs['Metallic'].default_value=metal
    for k,v in kw.items(): b.inputs[k].default_value=v
    return b
def math_(nt,op,x,y=None):
    n=nt.nodes.new('ShaderNodeMath'); n.operation=op
    for i,v in enumerate((x,y)):
        if v is None: continue
        if isinstance(v,(int,float)): n.inputs[i].default_value=v
        else: nt.links.new(v,n.inputs[i])
    return n.outputs[0]
def ramp(nt,fac,stops):
    r=nt.nodes.new('ShaderNodeValToRGB'); e=r.color_ramp.elements
    while len(e)<len(stops): e.new(.5)
    for el,(p,c) in zip(e,stops): el.position=p; el.color=c
    nt.links.new(fac,r.inputs[0]); return r.outputs[0]

# ---------- petal material: silk porcelain, light passes through, gold lip ----------
def petal_material(name,stops):
    m,nt,out=mat(name); L=nt.links.new
    uv=N(nt,'ShaderNodeUVMap'); sep=N(nt,'ShaderNodeSeparateXYZ'); L(uv.outputs[0],sep.inputs[0]); u=sep.outputs[0]; v=sep.outputs[1]
    av=math_(nt,'ABSOLUTE',math_(nt,'SUBTRACT',math_(nt,'MULTIPLY',v,2),1))
    mp=N(nt,'ShaderNodeMapping'); mp.inputs['Scale'].default_value=(2.2,26,1); L(uv.outputs[0],mp.inputs[0])
    ns=N(nt,'ShaderNodeTexNoise',Scale=1.0,Detail=6.0,Roughness=.62); L(mp.outputs[0],ns.inputs['Vector'])
    vein=ns.outputs['Fac']
    col=ramp(nt,math_(nt,'ADD',u,math_(nt,'MULTIPLY',math_(nt,'SUBTRACT',vein,.5),.55)),stops)
    b=bsdf(nt,(1,1,1,1),.42); L(col,b.inputs['Base Color'])
    b.inputs['Sheen Weight'].default_value=.35; b.inputs['Coat Weight'].default_value=.25; b.inputs['Coat Roughness'].default_value=.18
    bump=N(nt,'ShaderNodeBump',Strength=.45,Distance=.012); L(vein,bump.inputs['Height']); L(bump.outputs[0],b.inputs['Normal'])
    tr=N(nt,'ShaderNodeBsdfTranslucent'); L(col,tr.inputs['Color']); L(bump.outputs[0],tr.inputs['Normal'])
    mix=N(nt,'ShaderNodeMixShader'); mix.inputs[0].default_value=.38; L(b.outputs[0],mix.inputs[1]); L(tr.outputs[0],mix.inputs[2])
    gold=bsdf(nt,lin('ffc56a'),.24,1)
    edge=math_(nt,'MAXIMUM',math_(nt,'GREATER_THAN',av,.945),math_(nt,'GREATER_THAN',u,.985))
    mix2=N(nt,'ShaderNodeMixShader'); L(edge,mix2.inputs[0]); L(mix.outputs[0],mix2.inputs[1]); L(gold.outputs[0],mix2.inputs[2])
    L(mix2.outputs[0],out.inputs[0]); return m
pm=[petal_material('in',[(0,lin('1c0108')),(.4,lin('7a0620')),(.75,lin('e8362a')),(1,lin('ffa45e'))]),
    petal_material('mid',[(0,lin('2a020c')),(.3,lin('9a1030')),(.66,lin('f2624e')),(1,lin('ffd3bd'))]),
    petal_material('out',[(0,lin('3a0612')),(.25,lin('b42c46')),(.58,lin('ffb1a0')),(1,lin('fff4ec'))])]

# ---------- petal shape ----------
def petal(length,width,tilt,curl,cup,seed,nu=60,nv=30):
    r=random.Random(seed); twist=r.uniform(-.12,.12); ph=r.uniform(0,6)
    pts=[]; y=0; z=0; line=[]
    for i in range(nu+1):
        u=i/nu; th=tilt+curl*u**2.4-.35*math.sin(u*math.pi)*(1-u)
        if i: y+=math.sin(th)*length/nu; z+=math.cos(th)*length/nu
        line.append((y,z,th))
    for i,(y,z,th) in enumerate(line):
        u=i/nu
        w=width*math.sqrt(max(.0004,1-u**4.2))*(.14+.86*math.sin(min(1,u/.66)*math.pi/2))
        ny,nz=-math.cos(th),math.sin(th)   # inward normal
        for j in range(nv+1):
            v=j/nv*2-1
            c=cup*w*(v*v) - .09*length*max(0,(u-.72)/.28)**2*(1-v*v) + .016*length*math.sin(u*11+ph+v*3)*abs(v)**3*u + .006*length*math.sin(v*17+ph)*u + .012*noise.noise(Vector((u*4+seed,v*3,seed)))
            x=v*w*.5+twist*u*w
            pts.append((x,y+ny*c,z+nz*c,u,(v+1)/2))
    verts=[p[:3] for p in pts]; faces=[]
    for i in range(nu):
        for j in range(nv):
            k=i*(nv+1)+j; faces.append((k,k+1,k+nv+2,k+nv+1))
    me=bpy.data.meshes.new('p'); me.from_pydata(verts,[],faces); me.update()
    uvl=me.uv_layers.new()
    for poly in me.polygons:
        poly.use_smooth=True
        for li in poly.loop_indices:
            p=pts[me.loops[li].vertex_index]; uvl.data[li].uv=(p[3],p[4])
    ob=bpy.data.objects.new('petal',me); sc.collection.objects.link(ob)
    s=ob.modifiers.new('s','SOLIDIFY'); s.thickness=.007; s.offset=0
    ss=ob.modifiers.new('ss','SUBSURF'); ss.levels=1; ss.render_levels=2
    return ob,pts,nu,nv

def ease(x): x=max(0,min(1,x)); return x*x*(3-2*x)
T=a.time
GA=math.radians(137.508); COUNT=58; petals=[]
FZ=.34
for i in range(COUNT):
    t=(i/(COUNT-1))**.92                      # 0 heart -> 1 outer
    az=i*GA
    length=.34+1.14*t**.95; width=.24+.66*t**.75
    closed=.02+.34*t
    opened=.34+1.16*t**1.1
    if T is not None: OPEN=.8*ease((T-.06-(1-t)*.3)/.6)
    tilt=closed+(opened-closed)*OPEN+random.uniform(-.06,.06)
    curl=(-.75+.25*t)*(1-OPEN*t*1.2)+ OPEN*1.25*max(0,t-.5)
    ob,pts,nu,nv=petal(length,width,tilt,curl,.62-.34*t,i*7+1)
    rad=.17+.14*t**.6
    M=Matrix.Translation((math.sin(az)*-rad,math.cos(az)*rad,FZ-.16*t))@Matrix.Rotation(az,4,'Z')
    ob.matrix_world=M; ob.data.materials.append(pm[0 if t<.3 else 1 if t<.66 else 2]); petals.append((ob,pts,nu,nv,M,t))

# ---------- heart: gold filaments with beads ----------
def metal(name,hexc,rough):
    m,nt,out=mat(name); nt.links.new(bsdf(nt,lin(hexc),rough,1).outputs[0],out.inputs[0]); return m
gold=metal('gold','ffbe55',.2); gold2=metal('gold2','d98a2b',.34)
def bead(p,r,m,sub=2):
    bm=bmesh.new(); bmesh.ops.create_icosphere(bm,subdivisions=sub,radius=r)
    me=bpy.data.meshes.new('b'); bm.to_mesh(me); bm.free()
    for f in me.polygons: f.use_smooth=True
    o=bpy.data.objects.new('b',me); o.location=p; o.data.materials.append(m); sc.collection.objects.link(o); return o
for i in range(170):
    r=.2*math.sqrt(i/170); az=i*GA; h=.34+.2*random.random()+.2*(r/.2)
    base=Vector((math.cos(az)*r*.5,math.sin(az)*r*.5,FZ))
    tip=Vector((math.cos(az)*r*1.5,math.sin(az)*r*1.5,FZ+h))
    cu=bpy.data.curves.new('c','CURVE'); cu.dimensions='3D'; cu.bevel_depth=.0038; cu.bevel_resolution=2
    sp=cu.splines.new('BEZIER'); sp.bezier_points.add(1)
    p0,p1=sp.bezier_points
    p0.co=base; p0.handle_right=base+Vector((0,0,h*.6)); p0.handle_left=base
    p1.co=tip; p1.handle_left=tip-Vector((math.cos(az)*.02,math.sin(az)*.02,h*.35)); p1.handle_right=tip
    o=bpy.data.objects.new('c',cu); o.data.materials.append(gold2); sc.collection.objects.link(o)
    bead(tip,.012+.008*random.random(),gold)

# ---------- dew ----------
wm,nt,out=mat('dew'); g=bsdf(nt,(1,.93,.9,1),0.0,0,**{'Transmission Weight':1.0,'IOR':1.33,'Coat Weight':1.0}); nt.links.new(g.outputs[0],out.inputs[0])
dew=bead((0,0,-9),1,wm,3); 
def drop(p,n,r):
    o=bpy.data.objects.new('d',dew.data); sc.collection.objects.link(o)
    n=n.normalized(); q=n.to_track_quat('Z','Y')
    o.matrix_world=Matrix.LocRotScale(p+n*r*.45,q,Vector((r,r,r*.62)))
    o.visible_shadow=False
random.seed(12)
for ob,pts,nu,nv,M,t in petals:
    if t<.3: continue
    for _ in range(random.randint(3,10)):
        i=random.randint(int(nu*.25),int(nu*.9)); j=random.randint(3,nv-3)
        k=i*(nv+1)+j
        P=lambda k: M@Vector(pts[k][:3])
        p=P(k); n=(P(k+1)-p).cross(P(k+nv+1)-p)
        if n.dot(Vector((.7,-5,5))-p)<0: n=-n
        r=random.choice([.016,.02,.024,.03,.038,.055])*(.8+random.random()*.4)
        drop(p+n.normalized()*.006,n,r)
bpy.data.objects.remove(dew)

# ---------- water ----------
m,nt,out=mat('water'); L=nt.links.new
tc=N(nt,'ShaderNodeTexCoord')
ln=N(nt,'ShaderNodeVectorMath',operation='LENGTH'); L(tc.outputs['Object'],ln.inputs[0])
d=ln.outputs['Value']
rip=math_(nt,'MULTIPLY',math_(nt,'SINE',math_(nt,'MULTIPLY',d,13)),math_(nt,'DIVIDE',.35,math_(nt,'POWER',math_(nt,'ADD',d,.3),2.2)))
ns=N(nt,'ShaderNodeTexNoise',Scale=1.3,Detail=3.0); L(tc.outputs['Object'],ns.inputs['Vector'])
hgt=math_(nt,'ADD',rip,math_(nt,'MULTIPLY',ns.outputs['Fac'],.35))
bump=N(nt,'ShaderNodeBump',Strength=1.0,Distance=.07); L(hgt,bump.inputs['Height'])
b=bsdf(nt,lin('07090c'),.03); b.inputs['IOR'].default_value=1.45; L(bump.outputs[0],b.inputs['Normal']); L(b.outputs[0],out.inputs[0])
bpy.ops.mesh.primitive_plane_add(size=80); w=bpy.context.object; w.data.materials.append(m)
# fallen petals floating
random.seed(31)
for k,(x,y) in enumerate([(-1.55,-1.1),(1.7,-.5),(1.05,-2.0),(-2.1,1.2),(.2,-2.9),(2.4,1.9),(-1.0,2.6)]):
    ob,_,_,_=petal(.55,.34,math.pi/2-.06,-.16,.34,400+k)
    ob.matrix_world=Matrix.Translation((x,y,.012))@Matrix.Rotation(random.uniform(0,6.28),4,'Z'); ob.data.materials.append(pm[1+k%2])

# ---------- light and air ----------
wd=bpy.data.worlds.new('w'); sc.world=wd; wd.use_nodes=True; nt=wd.node_tree; nt.nodes.clear(); L=nt.links.new
out=nt.nodes.new('ShaderNodeOutputWorld')
tc=N(nt,'ShaderNodeTexCoord'); env=N(nt,'ShaderNodeTexEnvironment'); env.image=bpy.data.images.load(ENV)
L(tc.outputs['Generated'],env.inputs[0])
bg=N(nt,'ShaderNodeBackground',Strength=.16); L(env.outputs[0],bg.inputs[0]); L(bg.outputs[0],out.inputs[0])
def area(name,loc,color,power,size,target=(0,0,.5),shape='SQUARE'):
    l=bpy.data.lights.new(name,'AREA'); l.energy=power; l.color=color[:3]; l.size=size; l.shape=shape
    o=bpy.data.objects.new(name,l); o.location=loc; sc.collection.objects.link(o)
    o.rotation_euler=(Vector(target)-Vector(loc)).to_track_quat('-Z','Y').to_euler(); o.visible_camera=False; return o
area('key',(-3.2,-.3,3.2),lin('ffd7ae'),210,1.1)
area('rim',(2.4,2.8,1.5),lin('ff7a4a'),210,.9)
area('cool',(3.4,-1.8,2.2),lin('8fb4ff'),45,2.5)
area('heart',(0,-.05,1.25),lin('ffb45a'),7,.22,(0,0,0))
area('window',(-1.2,5.5,2.2),lin('9db6e8'),120,1.0,(0,0,.3))
m,nt,out=mat('pane'); e=N(nt,'ShaderNodeEmission',Color=lin('ffe2c0'),Strength=1.4); nt.links.new(e.outputs[0],out.inputs[0])
for ix in (0,1):
    for iz in (0,1,2):
        bpy.ops.mesh.primitive_plane_add(size=1,location=(-3.4+ix*1.05,11,.9+iz*1.55),rotation=(math.pi/2,0,0))
        pn=bpy.context.object; pn.scale=(.9,1.35,1); pn.data.materials.append(m)
# gold pollen in the air, some close to the lens
random.seed(77); mm,nt,out=mat('mote'); e=N(nt,'ShaderNodeEmission',Color=lin('ffc066'),Strength=4.0); nt.links.new(e.outputs[0],out.inputs[0])
for i in range(230):
    az=random.uniform(0,6.28); r=abs(random.gauss(0,1.5))+.15; z=.15+abs(random.gauss(.9,.8))
    bead((math.cos(az+(T or 0)*.35)*r,math.sin(az+(T or 0)*.35)*r*.9,z+(T or 0)*.28),random.choice([.004,.005,.006,.009])*random.uniform(.6,1.3),mm,1)
for i in range(16):
    mm2,nt,out=mat('low%d'%i); e=N(nt,'ShaderNodeEmission',Color=lin(random.choice(['ffb066','ff7a4a','ffe0b0','8fb4ff'])),Strength=random.uniform(4,12)); nt.links.new(e.outputs[0],out.inputs[0])
    bead((random.uniform(-4.5,4.5),random.uniform(2.6,8),random.uniform(.06,1.1)),random.uniform(.018,.045),mm2,2)
# far lanterns: soft round bokeh, mirrored in the water
random.seed(8)
for i in range(26):
    m,nt,out=mat('lamp%d'%i); e=N(nt,'ShaderNodeEmission',Color=lin(random.choice(['ffb066','ff8a4a','ffd9a0','7fa8ff'])),Strength=random.uniform(3,11)); nt.links.new(e.outputs[0],out.inputs[0])
    bead((random.uniform(-9,9),random.uniform(9,19),random.uniform(.05,3.2)),random.uniform(.03,.07),m,2)

cam=bpy.data.cameras.new('c'); cam.lens=72; co=bpy.data.objects.new('c',cam); sc.collection.objects.link(co); sc.camera=co
tgt=Vector((0,-.15,.42)); co.location=Vector((.5,-7.6,7.0)); co.rotation_euler=(tgt-co.location).to_track_quat('-Z','Y').to_euler()
cam.dof.use_dof=True; cam.dof.focus_distance=(Vector((0,-.25,.8))-co.location).length; cam.dof.aperture_fstop=.28
if a.shot=='macro':
    tgt=Vector((-.05,-.22,.78)); co.location=Vector((1.0,-3.1,3.45)); cam.lens=88
    co.rotation_euler=(tgt-co.location).to_track_quat('-Z','Y').to_euler(); cam.dof.focus_distance=(Vector((0,-.28,.86))-co.location).length; cam.dof.aperture_fstop=.95
if T is not None:
    k=ease(T)
    tgt=Vector((0,0,.95)).lerp(Vector((0,-.15,.42)),k); co.location=Vector((-.9,-6.0,3.2)).lerp(Vector((.5,-7.6,7.0)),k); co.location=tgt+(co.location-tgt)*(1+.30*math.sin(math.pi*k)+.27*k)
    co.rotation_euler=(tgt-co.location).to_track_quat('-Z','Y').to_euler()
    cam.dof.focus_distance=(Vector((0,-.3,.95))-co.location).length
sc.render.engine='CYCLES'; sc.cycles.samples=a.spp; sc.cycles.use_denoising=True; sc.cycles.use_adaptive_sampling=True
sc.cycles.max_bounces=8; sc.cycles.transparent_max_bounces=12
sc.render.resolution_x=a.res; sc.render.resolution_y=int(a.res*16/9)
sc.view_settings.view_transform='AgX'; sc.view_settings.look='AgX - Medium High Contrast'
sc.render.filepath=a.out; sc.render.image_settings.file_format='PNG'
bpy.ops.render.render(write_still=True)
