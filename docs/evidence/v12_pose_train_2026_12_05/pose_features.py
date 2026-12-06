"""Đặc trưng dùng chung cho train/replay V12; không sửa runtime production."""
import numpy as np
IDS=np.array([0,2,5,7,8,11,12,13,14,15,16])
SWAP=np.array([0,2,1,4,3,6,5,8,7,10,9])
# A4 (criteria_A4_2026_12_06.md): thêm miệng 9, 10 ở CUỐI để vai vẫn là vị trí 5, 6.
IDS_A4=np.array([0,2,5,7,8,11,12,13,14,15,16,9,10])
SWAP_A4=np.array([0,2,1,4,3,6,5,8,7,10,9,12,11])
CHEST,BELLY=np.array([0.,.45]),np.array([0.,1.10])  # đơn vị vai; thân vai->hông đo được 1,56-1,69
A4_BODY=[0,3,4,5,6,7,8,9,10]  # mũi, tai T/P, vai T/P, khuỷu T/P, cổ tay Pose T/P
PALM=[0,5,9,13,17]

def sample_pose(t,p,target,ids=IDS):
    """Đồng bộ clock của tay; vai là ngoại lệ nội suy đã duyệt."""
    p=p[:,ids];n=len(ids);xy=np.zeros((len(target),n,2),np.float32);seen=np.zeros((len(target),n),bool)
    valid=p[:,:,3]>=.5
    inside=(t>=min(target)-1e-4)&(t<=max(target)+1e-4)
    for point in range(n):
        indices=np.flatnonzero(valid[:,point]&inside)
        if not len(indices):continue
        times=t[indices]
        for j,q in enumerate(target):
            k=int(np.searchsorted(times,q))
            hit=next((h for h in (k-1,k) if 0<=h<len(times) and abs(times[h]-q)<1e-5),None)
            if hit is not None:
                seen[j,point]=True;xy[j,point]=p[indices[hit],point,:2]
            elif point not in (5,6) and 0<k<len(times) and times[k]-times[k-1]<=.150+1e-6:
                w=(q-times[k-1])/(times[k]-times[k-1])
                seen[j,point]=True
                xy[j,point]=(1-w)*p[indices[k-1],point,:2]+w*p[indices[k],point,:2]
    both=valid[:,5]&valid[:,6]
    # Không dùng vai từ ngoài đoạn được lấy mẫu.
    both &= inside
    if both.any():
        for h in (5,6):
            for d in (0,1):xy[:,h,d]=np.interp(target,t[both],p[both,h,d])
        # Sửa 06-12-2026 (criteria.md mục 2.6): vai được nội suy (hai đầu lấy mốc gần nhất) nên được tính là "thấy" ở mọi mốc.
        # Bản cũ chỉ bật cờ khi mốc trùng đúng thời điểm frame, làm 85% mốc mất toạ độ vai dù vai thấy 100% frame.
        seen[:,5:7]=True
    return xy,seen,bool(both.any())

def mirror_pose(xy,seen,swap=SWAP):
    a=xy[:,swap].copy();v=seen[:,swap].copy();a[:,:,0]=1-a[:,:,0]
    # Nội suy vai dùng cho gốc kể cả khi mask frame gốc là false.
    mask=v.copy();mask[:,5:7]=True;a[~mask]=0
    return a,v

def geometry_pose(xy,seen,g,rng,aspect=16/9):
    a=xy.astype(np.float64).copy();angle=np.radians(g['angle_deg']);c,s=np.cos(angle),np.sin(angle)
    dx=a[:,:,0]-.5;dy=(a[:,:,1]-.5)*aspect
    a[:,:,0]=.5+g['scale']*(c*dx-s*dy)+g['shift'][0]
    a[:,:,1]=.5+g['scale']*(s*dx+c*dy)/aspect+g['shift'][1]
    a+=rng.normal(0,.003,a.shape)
    valid=seen.copy();valid[:,5:7]=True;a[~valid]=0
    return a.astype(np.float32)

def features(hand,xy,seen,shape,arm,has_shoulders=True):
    if arm=='A0':return hand.astype(np.float32).copy()
    if not has_shoulders:return None
    height,width=shape;pixel=np.array([width,height]);p=xy*pixel
    mid=(p[:,5]+p[:,6])/2;origin=np.median(mid,axis=0);unit=float(np.median(np.linalg.norm(p[:,5]-p[:,6],axis=1)))
    if not np.isfinite(unit) or unit<=1e-6:return None
    h=hand.reshape(30,2,21,3).copy();hv=(np.count_nonzero(h,axis=(2,3))>=30)
    h[:,:,:,:2]=(h[:,:,:,:2]*pixel-origin)/unit;h[~hv]=0
    body=(p-origin)/unit;body[~seen]=0
    flags=np.column_stack([hv,seen[:,5]&seen[:,6]]).astype(np.float32)
    if arm=='A1':return np.concatenate([h.reshape(30,126),flags[:,:2]],1).astype(np.float32)
    base=np.concatenate([h.reshape(30,126),body.reshape(30,22),flags],1)
    if arm=='A2':return base.astype(np.float32)
    extra=np.zeros((30,28),np.float32)
    def angle(a,b):
        denom=np.linalg.norm(a)*np.linalg.norm(b)
        return float(np.arccos(np.clip(np.dot(a,b)/denom,-1,1))/np.pi) if denom>1e-12 else 0.
    for i in range(30):
        for side in range(2):
            shoulder,elbow,wrist=5+side,7+side,9+side
            if seen[i,shoulder] and seen[i,elbow]:extra[i,side*4:side*4+2]=body[i,elbow]-body[i,shoulder]
            if seen[i,elbow] and seen[i,wrist]:extra[i,side*4+2:side*4+4]=body[i,wrist]-body[i,elbow]
            if seen[i,[shoulder,elbow,wrist]].all():extra[i,8+side*2]=angle(body[i,shoulder]-body[i,elbow],body[i,wrist]-body[i,elbow])
            if seen[i,[5,6,elbow]].all():extra[i,9+side*2]=angle(body[i,6-side]-body[i,shoulder],body[i,elbow]-body[i,shoulder])
            if not hv[i,side]:continue
            for k,point in enumerate([0,8]):
                q=h[i,side,point,:2];start=12+side*8+k*4
                if seen[i,0]:extra[i,start]=np.linalg.norm(q-body[i,0])
                if seen[i,3:5].all():extra[i,start+1]=min(np.linalg.norm(q-body[i,j]) for j in [3,4])
                if seen[i,1:3].all():extra[i,start+2]=np.linalg.norm(q-body[i,1:3].mean(0))
                if seen[i,5:7].all():extra[i,start+3]=np.linalg.norm(q-np.array([0,.5]))
    return np.concatenate([base,extra],1).astype(np.float32)

def mirror_features(x,arm):
    y=x.copy();h=x[:,:126].reshape(30,2,21,3)[:,::-1].copy();h[:,:,:,0]*=-1;y[:,:126]=h.reshape(30,126)
    if arm=='A1':y[:,126:128]=x[:,126:128][:,::-1];return y
    p=x[:,126:148].reshape(30,11,2)[:,SWAP].copy();p[:,:,0]*=-1;y[:,126:148]=p.reshape(30,22)
    y[:,148:150]=x[:,148:150][:,::-1]
    if arm=='A3':
        v=x[:,151:159].reshape(30,2,2,2)[:,::-1].copy();v[:,:,:,0]*=-1;y[:,151:159]=v.reshape(30,8)
        y[:,159:163]=x[:,159:163].reshape(30,2,2)[:,::-1].reshape(30,4)
        y[:,163:179]=x[:,163:179].reshape(30,2,8)[:,::-1].reshape(30,16)
    return y


def features_a4(hand,xy,seen,shape,has_shoulders=True):
    """A4 (criteria_A4_2026_12_06.md): tay 126 + thân 9 điểm 18 + mốc vị trí cơ thể 20 + cờ 3 = 167.
    xy, seen: 13 điểm theo IDS_A4 (đã sample_pose với ids=IDS_A4)."""
    if not has_shoulders:return None
    height,width=shape;pixel=np.array([width,height]);p=xy*pixel
    mid=(p[:,5]+p[:,6])/2;origin=np.median(mid,axis=0);unit=float(np.median(np.linalg.norm(p[:,5]-p[:,6],axis=1)))
    if not np.isfinite(unit) or unit<=1e-6:return None
    h=hand.reshape(30,2,21,3).copy();hv=(np.count_nonzero(h,axis=(2,3))>=30)
    h[:,:,:,:2]=(h[:,:,:,:2]*pixel-origin)/unit;h[~hv]=0
    body=(p-origin)/unit;body[~seen]=0
    marks=np.zeros((30,2,5,2),np.float32)
    for i in range(30):
        eye=body[i,1:3].mean(0) if seen[i,1:3].all() else None
        mouth=body[i,11:13].mean(0) if seen[i,11:13].all() else None
        ears=[body[i,k] for k in (3,4) if seen[i,k]]
        for side in range(2):
            if not hv[i,side]:continue
            palm=h[i,side,PALM,:2].mean(0)
            ear=min(ears,key=lambda e:float(np.linalg.norm(palm-e))) if ears else None
            for k,target in enumerate((eye,ear,mouth,CHEST,BELLY)):
                if target is not None:marks[i,side,k]=palm-target
    flags=np.column_stack([hv,seen[:,5]&seen[:,6]]).astype(np.float32)
    return np.concatenate([h.reshape(30,126),body[:,A4_BODY].reshape(30,18),marks.reshape(30,20),flags],1).astype(np.float32)


# A5 (v12_round5_2026_12_07/criteria.md): 4 tham số ký hiệu. Pose theo IDS_A4.
A5_SIZE=197
FINGERS=[(2,3,4),(5,6,8),(9,10,12),(13,14,16),(17,18,20)]

def _unit(v):
    n=float(np.linalg.norm(v))
    return v/n if n>1e-9 else np.zeros_like(v)

def features_a5(hand,xy,seen,shape,has_shoulders=True):
    """97 số mỗi tay (hình dạng 60, gập 5, hướng 6, vị trí 24, chuyển động 2) × 2 + 3 cờ = 197."""
    if not has_shoulders:return None
    height,width=shape;pixel=np.array([width,height]);p=xy*pixel
    mid=(p[:,5]+p[:,6])/2;origin=np.median(mid,axis=0);unit=float(np.median(np.linalg.norm(p[:,5]-p[:,6],axis=1)))
    if not np.isfinite(unit) or unit<=1e-6:return None
    h=hand.reshape(30,2,21,3).astype(np.float64);hv=(np.count_nonzero(h,axis=(2,3))>=30)
    px=h*np.array([width,height,width])  # điểm ảnh; z theo cùng thang x
    body=(p-origin)/unit;body[~seen]=0
    out=np.zeros((30,2,97),np.float64)
    for side in range(2):
        prev=None
        for i in range(30):
            if not hv[i,side]:prev=None;continue
            q=px[i,side];size=float(np.linalg.norm(q[9,:2]-q[0,:2]))
            if size<=1e-6:prev=None;continue
            rel=(q[1:]-q[0])/size;f=out[i,side]
            f[:60]=rel.reshape(60)
            for k,(a,b,c) in enumerate(FINGERS):
                u,w=q[b]-q[a],q[c]-q[b];d=np.linalg.norm(u)*np.linalg.norm(w)
                f[60+k]=float(np.arccos(np.clip(np.dot(u,w)/d,-1,1))/np.pi) if d>1e-12 else 0.
            f[65:68]=_unit(np.cross(q[5]-q[0],q[17]-q[0]));f[68:71]=_unit(q[8]-q[5])
            local=(q[:,:2]-origin)/unit;palm=local[PALM].mean(0);tip=local[8]
            eye=body[i,1:3].mean(0) if seen[i,1:3].all() else None
            mouth=body[i,11:13].mean(0) if seen[i,11:13].all() else None
            ears=[body[i,k] for k in (3,4) if seen[i,k]]
            nose=body[i,0] if seen[i,0] else None
            for j,point in enumerate((palm,tip)):
                ear=min(ears,key=lambda e:float(np.linalg.norm(point-e))) if ears else None
                for k,target in enumerate((eye,nose,mouth,ear,CHEST,BELLY)):
                    if target is not None:f[71+j*12+k*2:73+j*12+k*2]=point-target
            if prev is not None:f[95:97]=palm-prev
            prev=palm
    flags=np.column_stack([hv,seen[:,5]&seen[:,6]])
    return np.concatenate([out.reshape(30,194),flags],1).astype(np.float32)
