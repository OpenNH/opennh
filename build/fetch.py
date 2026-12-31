"""python3 build/fetch.py <slug> [--force]   Public records for one town -> raw/<slug>/. Same steps for every town.
Every state query is paged and the rows received are checked against the count the server reports. No owner names are requested."""
import json,math,sys,time,urllib.parse,urllib.request,io
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from PIL import Image
from common import ROOT,safe,dump,town
Image.MAX_IMAGE_PIXELS=None
IM='https://nhgeodata.unh.edu/image/rest/services/ImageServices'
slug=sys.argv[1];C=town(slug);OUT=ROOT/'raw'/slug;FORCE='--force' in sys.argv;t0=time.time()
G='https://nhgeodata.unh.edu/nhgeodata/rest/services';D='https://maps.dot.nh.gov/arcgis_server/rest/services';F='https://services2.arcgis.com/FiaPA4ga0iQKduv3/arcgis/rest/services/USA_Structures_View/FeatureServer/0'
def get(u,data=None,tries=5,to=90):
    for k in range(tries):
        try:
            r=urllib.request.Request(u,data=urllib.parse.urlencode(data).encode() if data else None,headers={'User-Agent':'map-builder/1.0'})
            return urllib.request.urlopen(r,timeout=to).read()
        except Exception as e:
            if k==tries-1: raise
            time.sleep(2*(k+1))
def jq(u,**p):
    for k in range(4):
        d=json.loads(get(u+'/query',{'f':'json','outSR':26919,**p}))
        if 'error' not in d: return d
        time.sleep(2+2*k)
    raise SystemExit(f'{u}: {d["error"]}')
def rows(name,u,fields,step=1000,**p):
    f=OUT/f'{name}.json'
    if f.exists() and not FORCE: return json.loads(f.read_text())
    n=jq(u,returnCountOnly='true',**p)['count'];ids=sorted(jq(u,returnIdsOnly='true',**p).get('objectIds') or []);assert len(ids)==n,(name,len(ids),n)
    parts=[ids[i:i+step] for i in range(0,n,step)]
    def part(q): return jq(u,objectIds=','.join(map(str,q)),outFields=fields,returnGeometry='false' if name=='cama' else 'true')['features']
    with ThreadPoolExecutor(4) as ex: got=[x for a in ex.map(part,parts) for x in a]
    assert len(got)==n,f'{name}: the server has {n}, received {len(got)}';dump(f,got);print(f'{time.time()-t0:5.0f}s {name}: {n} of {n}',flush=True);return got
b=rows('bound',G+'/Topical/CV_AdministrativeAndPoliticalBoundaries/MapServer/0','NAME,FIPS',where=f"UPPER(NAME)='{C['name'].upper().replace(chr(39),chr(39)*2)}'");assert len(b)==1,[x['attributes'] for x in b]
xs=[x for r in b[0]['geometry']['rings'] for x,_ in r];ys=[y for r in b[0]['geometry']['rings'] for _,y in r];X0,X1,Y0,Y1=min(xs),max(xs),min(ys),max(ys);PAD=60
env=dict(geometry=json.dumps({'xmin':X0-PAD,'ymin':Y0-PAD,'xmax':X1+PAD,'ymax':Y1+PAD,'spatialReference':{'wkid':26919}}),geometryType='esriGeometryEnvelope',inSR=26919,spatialRel='esriSpatialRelIntersects')
P=G+'/CAD/ParcelMosaic/MapServer';H=D+'/Highways/NHDOT_HIGHWAYS_Public_Private_Roads/FeatureServer';up=C['name'].upper().replace("'","''");PN=C.get('parcel_name',C['name']).upper();CN=C.get('cama_name',PN).upper()
RF='UNIQUE_ID,STREET,TOWN_NAME,FUNCT_SYSTEM_DESCR,LEGIS_CLASS,SURF_TYPE,ROADWAY_WIDTH,NUM_LANES,DIRECTION_WAY,AADT,AADT_CURR_YEAR,AADT_SOURCE,COUNTER_ID,JURISDICTION'
def osm(name='osm',tags=None):
    f=OUT/f'{name}.json'
    if f.exists() and not FORCE: return
    if '--no-osm' in sys.argv: return   # the open map comes from the statewide file instead
    import pyproj;W=pyproj.Transformer.from_crs(26919,4326,always_xy=True).transform;c=[W(x,y) for x in(X0-900,X1+900) for y in(Y0-900,Y1+900)];bb=f'{min(q[1] for q in c):.5f},{min(q[0] for q in c):.5f},{max(q[1] for q in c):.5f},{max(q[0] for q in c):.5f}'
    tags=tags or ['nwr["natural"~"^(water|wetland)$"]','way["waterway"~"^(river|stream)$"]','way["leisure"~"^(park|pitch|golf_course|playground|recreation_ground)$"]','way["landuse"~"^(cemetery|recreation_ground)$"]','way["amenity"="parking"]','node["highway"~"^(traffic_signals|crossing)$"]','way["highway"="footway"]["footway"="sidewalk"]','way["highway"]["sidewalk"]','nwr["name"]["amenity"~"^(school|college|university|library|townhall|hospital|police|fire_station|community_centre)$"]','nwr["name"]["leisure"~"^(park|golf_course|stadium|nature_reserve)$"]','nwr["name"]["shop"="mall"]','node["place"~"^(village|hamlet|neighbourhood|suburb|locality)$"]','nwr["natural"="peak"]["name"]']
    import fcntl;lock=open(safe(ROOT/'raw/osm.lock'),'w');fcntl.flock(lock,fcntl.LOCK_EX)   # one question at a time to the open map, however many towns are running
    q=f'[out:json][timeout:120][bbox:{bb}];('+''.join(t+';' for t in tags)+');out geom qt;'
    for k in range(6):
        for host in('https://overpass-api.de/api/interpreter','https://overpass.kumi.systems/api/interpreter'):
            try:
                d=json.loads(get(host,{'data':q},tries=1,to=150));assert d['elements'] and not d.get('remark'),d.get('remark');dump(f,d['elements']);print(f'{time.time()-t0:5.0f}s {name}: {len(d["elements"])}',flush=True);return
            except Exception as e: print('  osm retry',host.split('/')[2],str(e)[:90],flush=True);time.sleep(6*(k+1))
    raise SystemExit('OpenStreetMap did not answer')
def dem():
    f=OUT/'dem.npz'
    if f.exists() and not FORCE: return
    c=10.;x0=math.floor((X0-400)/20)*20;y1=math.ceil((Y1+400)/20)*20;nx=int((X1+400-x0)/c)+2;ny=int((y1-Y0+400)/c)+2
    a=np.zeros((ny,nx),'f4');K=2500
    for j in range(0,ny,K):
        for i in range(0,nx,K):
            w,h=min(K,nx-i),min(K,ny-j);u='https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/ImageServer/exportImage?'+urllib.parse.urlencode({'bbox':f'{x0+i*c},{y1-(j+h)*c},{x0+(i+w)*c},{y1-j*c}','bboxSR':26919,'imageSR':26919,'size':f'{w},{h}','format':'tiff','pixelType':'F32','interpolation':'RSP_BilinearInterpolation','f':'image'})
            im=np.asarray(Image.open(io.BytesIO(get(u,to=150))),dtype='f4');assert im.shape==(h,w),(im.shape,h,w);a[j:j+h,i:i+w]=im
    # the survey stops offshore: open ocean is set to sea level, but only where the land beside the gap is itself at sea level
    from scipy.ndimage import binary_dilation
    gap=~np.isfinite(a)|(np.abs(a)>5000)
    if gap.any():
        gap=binary_dilation(gap,iterations=2);rim=binary_dilation(gap,iterations=3)&~gap;assert rim.any() and np.median(a[rim])<4,('elevation gap inland',float(np.median(a[rim])) if rim.any() else None);a=np.where(gap,0,a);print(f'elevation gap over the sea {gap.mean()*100:.0f}% of the square',flush=True)
    if C.get('sea'):   # stray points at the ocean edge of the survey, where it blends into "no reading"
        bad=a<-5
        if bad.any(): assert bad.mean()<.002,('too many low points',float(bad.mean()));a=np.where(bad,np.median(a[a<0]),a);print(f'stray low points at the ocean edge {int(bad.sum())}',flush=True)
    assert a.min()>-40 and a.max()<2000,(a.min(),a.max());np.savez_compressed(safe(f),z=a,x0=x0,y1=y1,c=c);print(f'{time.time()-t0:5.0f}s elevation {nx}x{ny}, {a.min():.0f} to {a.max():.0f} m',flush=True)
def naip():
    if (OUT/'naip/done').exists() and not FORCE: return
    S=1140;x0=math.floor((X0-40)/20)*20;y1=math.ceil((Y1+40)/20)*20;nx=math.ceil((X1+40-x0)/S);ny=math.ceil((y1-Y0+40)/S)
    from shapely.geometry import Polygon,box
    T=max((Polygon(r) for r in b[0]['geometry']['rings']),key=lambda p:p.area).buffer(0);todo=[(i,j) for i in range(nx) for j in range(ny) if box(x0+i*S,y1-(j+1)*S,x0+(i+1)*S,y1-j*S).intersects(T)]
    # sharp photos only where there is a road or a building; empty woods get a small one
    from shapely.geometry import LineString,Point;from shapely.strtree import STRtree
    G=[LineString(p) for n in('roads_pub','roads_priv') for r in json.loads((OUT/f'{n}.json').read_text()) if r.get('geometry') and (r['attributes']['TOWN_NAME'] or '').upper()==C.get('road_name',C['name']).upper() for p in r['geometry']['paths'] if len(p)>1]+[Point(r['geometry']['rings'][0][0]) for r in json.loads((OUT/'bld.json').read_text()) if r.get('geometry') and r['geometry'].get('rings')];t_=STRtree(G);fine={(i,j) for i,j in todo if any(G[int(k)].intersects(box(x0+i*S-40,y1-(j+1)*S-40,x0+(i+1)*S+40,y1-j*S+40)) for k in t_.query(box(x0+i*S-40,y1-(j+1)*S-40,x0+(i+1)*S+40,y1-j*S+40)))}
    def one(q):
        i,j=q;n=1140 if q in fine else 285;p=OUT/f'naip/{i}_{j}.jpg'
        if p.exists() and p.stat().st_size>(5000 if n==1140 else 900): return
        u=IM+'/NH_NAIP_2023_30cm/ImageServer/exportImage?'+urllib.parse.urlencode({'bbox':f'{x0+i*S},{y1-(j+1)*S},{x0+(i+1)*S},{y1-j*S}','bboxSR':26919,'imageSR':26919,'size':f'{n},{n}','format':'jpg','bandIds':'0,1,2','compressionQuality':88,'f':'image'})
        r=get(u,to=120);im=Image.open(io.BytesIO(r));assert im.size==(n,n);safe(p).write_bytes(r)
    with ThreadPoolExecutor(5) as ex: list(ex.map(one,todo))
    dump(OUT/'naip/done',{'x0':x0,'y1':y1,'S':S,'have':todo,'fine':sorted(fine)});print(f'{time.time()-t0:5.0f}s aerial photos: {len(todo)} squares, {len(fine)} sharp',flush=True)
def tall():
    """Height of whatever stands on the ground, 2 m squares, from the state's laser survey (NH GRANIT nDSM, 2020)."""
    f=OUT/'tall.npz'
    if f.exists() and not FORCE: return
    x0=math.floor((X0-40)/20)*20;y1=math.ceil((Y1+40)/20)*20;nx=int((X1+40-x0)/2)+1;ny=int((y1-Y0+40)/2)+1;A=np.zeros((ny,nx),'u2');K=1000
    from shapely.geometry import Polygon,box
    TT=max((Polygon(r) for r in b[0]['geometry']['rings']),key=lambda p:p.area).buffer(60)
    def one(q):
        i,j=q;w,h=min(K,nx-i),min(K,ny-j)
        im=Image.open(io.BytesIO(get(IM+'/nDSM_NH/ImageServer/exportImage?'+urllib.parse.urlencode({'bbox':f'{x0+i*2},{y1-(j+h)*2},{x0+(i+w)*2},{y1-j*2}','bboxSR':26919,'imageSR':26919,'size':f'{w},{h}','format':'tiff','pixelType':'F32','f':'image'}),to=120)))
        n=im.tag_v2.get(279) or im.tag_v2.get(325)
        if n and not any(n if isinstance(n,(tuple,list)) else (n,)): print('  nothing standing in block',i,j,'(open water)',flush=True);return   # the server sends a picture with no contents for the middle of a lake
        im=np.asarray(im,dtype='f4');assert im.shape==(h,w),(im.shape,h,w);im=np.where(np.isfinite(im)&(im>-5)&(im<150),im,0);A[j:j+h,i:i+w]=(np.clip(im,0,150)*100).astype('u2')
    with ThreadPoolExecutor(4) as ex: list(ex.map(one,[(i,j) for i in range(0,nx,K) for j in range(0,ny,K) if box(x0+i*2,y1-(j+K)*2,x0+(i+K)*2,y1-j*2).intersects(TT)]))
    assert A.max()>500;np.savez_compressed(safe(f),z=A,x0=x0,y1=y1,c=2);print(f'{time.time()-t0:5.0f}s heights {nx}x{ny}',flush=True)
jobs=[lambda:rows('parcels',P+'/1','DisplayId,U_ID,SLUC,StreetAddress',where=f"UPPER(Town)='{PN}'"),lambda:rows('cama',P+'/3','DisplayId,U_ID,SLUC,StreetAddress,Unit',where=f"UPPER(TownName)='{CN}'"),
      lambda:rows('roads_pub',H+'/1',RF,where='1=1',**env),lambda:rows('roads_priv',H+'/2',RF,where='1=1',**env),lambda:rows('bld',F,'OCC_CLS,PRIM_OCC,HEIGHT,SQFEET,OUTBLDG,IMAGE_DATE',where='1=1',**env),
      lambda:osm('ways',['way["highway"]["bridge"]','way["highway"="service"]','way["highway"~"^(footway|path|cycleway)$"]','way["railway"="rail"]']),
      lambda:rows('signals',D+'/Traffic/NHDOT_SIGNALS_AND_BEACONS/FeatureServer/0','ASSET_DESCRIPTION,ASSET_STATUS,ASSET_TYPE',where='1=1',**env),osm,dem,tall,naip]
jobs=[naip] if '--photos' in sys.argv else jobs[:-1] if '--records' in sys.argv else jobs
bad=[]
def run(j):
    try: j()
    except BaseException as e: bad.append(str(e)[:300])
last=[j for j in jobs if j is naip]
with ThreadPoolExecutor(4) as ex: list(ex.map(run,[j for j in jobs if j is not naip]))
if not bad: [run(j) for j in last]
print(slug,'FAILED: '+' | '.join(bad) if bad else 'all fetched',f'{time.time()-t0:.0f}s');sys.exit(bool(bad))
