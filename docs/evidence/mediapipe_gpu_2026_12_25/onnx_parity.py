import numpy as np, tensorflow as tf, onnxruntime as ort
rng=np.random.default_rng(0)
for m in ["hand_detector","hand_landmarks_detector"]:
    it=tf.lite.Interpreter(f"task/{m}.tflite"); it.allocate_tensors()
    ind=it.get_input_details()[0]; outs=it.get_output_details()
    s=ort.InferenceSession(f"{m}.onnx",providers=["CPUExecutionProvider"])
    print(m,"in",ind["shape"],[ (o["name"],tuple(o["shape"])) for o in outs], [ (i.name,i.shape) for i in s.get_inputs()])
    worst=0
    for k in range(5):
        x=rng.random(ind["shape"],dtype=np.float32)
        it.set_tensor(ind["index"],x); it.invoke()
        t=[it.get_tensor(o["index"]) for o in outs]
        o=s.run(None,{s.get_inputs()[0].name:x})
        for a in t:
            b=min(o,key=lambda b: np.inf if b.shape!=a.shape else np.abs(b-a).max())
            worst=max(worst,float(np.abs(b-a).max()))
    print("  max abs diff",worst)
