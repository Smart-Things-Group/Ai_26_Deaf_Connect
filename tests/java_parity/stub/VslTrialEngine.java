package vn.deafconnect.pilot;

/** Test stub: only the Frame fields SignRegionResampler needs (no Android classes). */
final class VslTrialEngine {
    static final class Frame {
        final long timestampMs; final float[] features;
        Frame(Object bitmap, long t, float[] f, long capturedAt) { timestampMs = t; features = f.clone(); }
    }
}
