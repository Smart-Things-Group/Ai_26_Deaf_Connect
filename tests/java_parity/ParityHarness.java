package vn.deafconnect.pilot;

import java.io.*;
import java.util.*;

/** Runs the ORIGINAL Java (see original/) on cases from stdin; prints exact float bits. */
public final class ParityHarness {
    static float bits(String s) { return Float.intBitsToFloat((int) Long.parseLong(s, 16)); }
    static String hex(float f) { return Integer.toHexString(Float.floatToIntBits(f)); }
    static float[] vector(String[] p, int at) {
        float[] v = new float[126];
        for (int i = 0; i < 126; i++) v[i] = bits(p[at + i]);
        return v;
    }
    public static void main(String[] args) throws Exception {
        BufferedReader in = new BufferedReader(new InputStreamReader(System.in));
        PrintStream out = new PrintStream(new BufferedOutputStream(System.out, 1 << 16), false);
        String line;
        while ((line = in.readLine()) != null) {
            String[] head = line.trim().split(" ");
            if (head[0].equals("RESAMPLE")) {
                List<VslTrialEngine.Frame> frames = new ArrayList<>();
                for (int i = Integer.parseInt(head[1]); i > 0; i--) {
                    String[] p = in.readLine().split(" ");
                    long t = Long.parseLong(p[0]);
                    frames.add(new VslTrialEngine.Frame(null, t, vector(p, 1), t));
                }
                try {
                    StringBuilder b = new StringBuilder();
                    for (VslTrialEngine.Frame f : SignRegionResampler.sample(frames)) {
                        b.append(f.timestampMs);
                        for (float v : f.features) b.append(' ').append(hex(v));
                        b.append('\n');
                    }
                    out.print(b);
                } catch (IllegalArgumentException e) { out.println("ERR"); }
            } else if (head[0].equals("MOTION")) {
                float[] a = vector(in.readLine().split(" "), 0), b = vector(in.readLine().split(" "), 0);
                out.println(hex(VslOnlineSignSegmenter.motion(a, b)));
            } else if (head[0].equals("DECIDE")) {
                out.println(VslClassDecision.choose(new float[]{bits(head[1]), bits(head[2]), bits(head[3])}, bits(head[4])));
            } else if (head[0].equals("SEG")) {
                VslOnlineSignSegmenter s = new VslOnlineSignSegmenter();
                float[] zero = new float[126];
                for (int i = Integer.parseInt(head[1]); i > 0; i--) {
                    String[] p = in.readLine().split(" ");
                    VslOnlineSignSegmenter.Region r = null;
                    if (p[0].equals("T")) s.tick(Long.parseLong(p[1]));
                    else if (p[0].equals("C")) s.clear();
                    else r = s.observe(new VslOnlineSignSegmenter.Sample(Long.parseLong(p[1]), zero, p[2].equals("1"), bits(p[3])));
                    StringBuilder b = new StringBuilder(s.reason).append(' ').append(s.active() ? 1 : 0);
                    if (r != null) {
                        b.append(' ').append(r.evidence).append(' ').append(r.boundaryAt).append(' ').append(r.readyAt);
                        for (VslOnlineSignSegmenter.Sample v : r.samples) b.append(' ').append(v.at);
                    }
                    out.println(b);
                }
            }
        }
        out.flush();
    }
}
