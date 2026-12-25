import mediapipe as mp, numpy as np, time
v=mp.tasks.vision
for name,d in [("CPU",mp.tasks.BaseOptions.Delegate.CPU),("GPU",mp.tasks.BaseOptions.Delegate.GPU)]:
    try:
        t=time.time()
        lm=v.HandLandmarker.create_from_options(v.HandLandmarkerOptions(base_options=mp.tasks.BaseOptions(model_asset_path="server/models/mediapipe/hand_landmarker_float16_v1.task",delegate=d),running_mode=v.RunningMode.VIDEO,num_hands=2))
        img=mp.Image(image_format=mp.ImageFormat.SRGB,data=np.zeros((640,480,3),np.uint8))
        r=lm.detect_for_video(img,0)
        print(name,"OK create+1 frame %.2fs"%(time.time()-t))
        lm.close()
    except Exception as e:
        print(name,"FAIL",type(e).__name__,e)
