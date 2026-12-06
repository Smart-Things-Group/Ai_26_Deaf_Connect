"""Kiểm tra số học và các hợp đồng được duyệt; không thay kiểm thử camera."""
import unittest
import numpy as np
from pose_features import features,mirror_features,mirror_pose,sample_pose
class FeaturesTest(unittest.TestCase):
 def test_shapes_missing_mirror(self):
  rng=np.random.default_rng(7);hand=rng.uniform(.1,.9,(30,126)).astype(np.float32);hand[:,:63]=0
  p=rng.uniform(.2,.8,(30,11,2)).astype(np.float32);p[:,5]=[.3,.4];p[:,6]=[.7,.4];seen=np.ones((30,11),bool)
  mh=hand.reshape(30,2,21,3)[:,::-1].copy();mh[:,0,:,0]=1-mh[:,0,:,0];mh[:,1]=0;mp,ms=mirror_pose(p,seen)
  for arm,size in [('A1',128),('A2',151),('A3',179)]:
   x=features(hand,p,seen,(640,360),arm);self.assertEqual(x.shape,(30,size));self.assertTrue(np.isfinite(x).all());self.assertTrue((x[:,:63]==0).all())
   np.testing.assert_allclose(mirror_features(mirror_features(x,arm),arm),x,atol=1e-6)
   np.testing.assert_allclose(mirror_features(x,arm),features(mh.reshape(30,126),mp,ms,(640,360),arm),atol=2e-6)
   self.assertIsNone(features(hand,p,seen,(640,360),arm,False))
 def test_gap_and_visibility(self):
  t=np.array([0.,.1,.4]);p=np.ones((3,33,5),np.float32);p[:,:,:2]=np.array([0,.1,.4])[:,None,None]
  xy,seen,ok=sample_pose(t,p,np.array([0.,.05,.1,.25,.4]));self.assertTrue(ok);self.assertTrue(seen[1,0]);self.assertFalse(seen[3,0]);self.assertTrue((xy[3,0]==0).all());self.assertAlmostEqual(float(xy[1,0,0]),.05)
  t=np.array([0.,.05,.10]);p=np.ones((3,33,5),np.float32);p[:,:,:2]=t[:,None,None];p[1,0,3]=0
  xy,seen,_=sample_pose(t,p,t)
  self.assertTrue(seen[1,0]);self.assertAlmostEqual(float(xy[1,0,0]),.05)
 def test_interpolated_shoulders_are_seen_at_every_sample(self):
  # Lỗi 06-12: mốc nằm giữa hai frame làm mất cờ vai. Vai thấy ở mọi frame thì 30/30 mốc phải có vai.
  t=np.arange(20)/30.;p=np.zeros((20,33,5),np.float32);p[:,:,3]=1;p[:,11,:2]=[.3,.4];p[:,12,:2]=[.7,.4]
  target=np.linspace(t[0],t[-1],30)
  xy,seen,ok=sample_pose(t,p,target)
  self.assertTrue(ok);self.assertTrue(seen[:,5:7].all())
  x=features(np.zeros((30,126),np.float32),xy,seen,(640,360),'A2')
  self.assertTrue((x[:,150]==1).all());self.assertTrue(np.allclose(x[:,136:140],[-.5,0,.5,0],atol=1e-5))
 def test_a4_shape_markers_and_mirror(self):
  from pose_features import features_a4,IDS_A4,SWAP_A4
  rng=np.random.default_rng(3);t=np.arange(40)/30.;target=np.linspace(t[0],t[-1],30)
  p=np.zeros((40,33,5),np.float32);p[:,:,3]=1;p[:,:,:2]=rng.uniform(.3,.7,(40,33,2))
  p[:,11,:2]=[.3,.4];p[:,12,:2]=[.7,.4]
  xy,seen,ok=sample_pose(t,p,target,IDS_A4);self.assertEqual(xy.shape,(30,13,2));self.assertTrue(seen[:,5:7].all())
  hand=rng.uniform(.2,.8,(30,126)).astype(np.float32);hand[:,63:]=0
  x=features_a4(hand,xy,seen,(640,360),ok);self.assertEqual(x.shape,(30,167));self.assertTrue(np.isfinite(x).all())
  self.assertTrue((x[:,164:166]==[[1,0]]).all());self.assertTrue((x[:,144+10:144+20]==0).all())  # tay Right không thấy
  # Mốc bụng: dy = tâm bàn tay - 1,10
  h=x[:,:126].reshape(30,2,21,3);palm=h[:,0,[0,5,9,13,17],:2].mean(1)
  np.testing.assert_allclose(x[:,144+8:144+10],palm-[0,1.10],atol=1e-5)
  mh=hand.reshape(30,2,21,3)[:,::-1].copy();mh[:,1,:,0]=1-mh[:,1,:,0];mh[:,0]=0
  mxy,mseen=mirror_pose(xy,seen,SWAP_A4);y=features_a4(mh.reshape(30,126),mxy,mseen,(640,360),ok)
  hx=x[:,:126].reshape(30,2,21,3)[:,::-1].copy();hx[:,:,:,0]*=-1
  np.testing.assert_allclose(y[:,:126],hx.reshape(30,126),atol=2e-5)
  mx=x[:,144:164].reshape(30,2,5,2)[:,::-1].copy();mx[:,:,:,0]*=-1
  np.testing.assert_allclose(y[:,144:164],mx.reshape(30,20),atol=2e-5)
 def _a5_input(self):
  from pose_features import IDS_A4
  rng=np.random.default_rng(5);t=np.arange(40)/30.;target=np.linspace(t[0],t[-1],30)
  p=np.zeros((40,33,5),np.float32);p[:,:,3]=1;p[:,:,:2]=rng.uniform(.3,.7,(40,33,2))
  p[:,11,:2]=[.3,.4];p[:,12,:2]=[.7,.4]
  xy,seen,ok=sample_pose(t,p,target,IDS_A4)
  hand=rng.uniform(.3,.7,(30,126)).astype(np.float32);hand[:,63:]=0;hand[10:12,:63]=0
  return hand,xy,seen,ok
 def test_a5_shape_missing_and_invariance(self):
  from pose_features import features_a5
  hand,xy,seen,ok=self._a5_input();x=features_a5(hand,xy,seen,(640,360),ok)
  self.assertEqual(x.shape,(30,197));self.assertTrue(np.isfinite(x).all())
  self.assertTrue((x[:,97:194]==0).all());self.assertTrue((x[10:12,:97]==0).all())
  visible=((np.arange(30)<10)|(np.arange(30)>11)).astype(np.float32)
  np.testing.assert_array_equal(x[:,194],visible);self.assertTrue((x[:,195]==0).all());self.assertTrue((x[:,196]==1).all())
  self.assertTrue((x[12,95:97]==0).all())  # mẫu ngay sau khi mất tay: không có chuyển động
  # Dời + thu phóng tay quanh cổ tay: hình dạng, gập, hướng không đổi
  h=hand.reshape(30,2,21,3).copy();w=h[:,:1].copy();h2=(h-w)*1.3+w+np.array([.05,-.03,0]);h2[10:12]=0;h2[:,1]=0
  y=features_a5(h2.reshape(30,126).astype(np.float32),xy,seen,(640,360),ok)
  np.testing.assert_allclose(y[:,:71],x[:,:71],atol=2e-4)
  self.assertIsNone(features_a5(hand,xy,seen,(640,360),False))
 def test_a5_mirror(self):
  from pose_features import features_a5,SWAP_A4
  hand,xy,seen,ok=self._a5_input();x=features_a5(hand,xy,seen,(640,360),ok)
  mh=hand.reshape(30,2,21,3)[:,::-1].copy();mh[:,1,:,0]=1-mh[:,1,:,0];mh[:,0]=0
  mxy,mseen=mirror_pose(xy,seen,SWAP_A4);y=features_a5(mh.reshape(30,126),mxy,mseen,(640,360),ok)
  a,b=x[:,:97],y[:,97:194]
  np.testing.assert_allclose(b[:,:60].reshape(30,20,3),a[:,:60].reshape(30,20,3)*[-1,1,1],atol=2e-4)
  np.testing.assert_allclose(b[:,60:65],a[:,60:65],atol=2e-4)
  np.testing.assert_allclose(b[:,65:68],a[:,65:68]*[1,-1,-1],atol=2e-4)
  np.testing.assert_allclose(b[:,68:71],a[:,68:71]*[-1,1,1],atol=2e-4)
  np.testing.assert_allclose(b[:,71:97].reshape(30,13,2),a[:,71:97].reshape(30,13,2)*[-1,1],atol=2e-4)
  self.assertTrue((y[:,:97]==0).all())
if __name__=='__main__':unittest.main()
