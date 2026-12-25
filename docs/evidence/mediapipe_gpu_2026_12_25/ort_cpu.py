import onnxruntime as ort, numpy as np, time
for m,s in [("hand_detector",192),("hand_landmarks_detector",224)]:
    se=ort.InferenceSession("/home/proe/bench/mp_gpu/%s.onnx"%m,providers=["CPUExecutionProvider"])
    x=np.random.rand(1,s,s,3).astype(np.float32); n=se.get_inputs()[0].name
    for _ in range(20): se.run(None,{n:x})
    t=[]
    for _ in range(200):
        a=time.perf_counter(); se.run(None,{n:x}); t.append((time.perf_counter()-a)*1000)
    print(m,"ORT CPU median %.2f ms p95 %.2f ms"%(np.median(t),np.percentile(t,95)))
