package vn.deafconnect.pilot;

import java.util.*;

/** Manual experimental region. No repetition or bridging long missing-hand gaps. */
final class SignRegionResampler {
    static List<VslTrialEngine.Frame> sample(List<VslTrialEngine.Frame> input) {
        if(input.size()<2)throw new IllegalArgumentException("Cần ít nhất hai mẫu camera");
        long start=input.get(0).timestampMs,end=input.get(input.size()-1).timestampMs;
        if(end-start<29)throw new IllegalArgumentException("Vùng ký quá ngắn");
        ArrayList<VslTrialEngine.Frame> out=new ArrayList<>();
        for(int j=0;j<30;j++) {
            long t=start+Math.round((end-start)*j/29.0); float[] values=new float[126];
            if(input.size()>=30) {
                VslTrialEngine.Frame nearest=input.get(0);
                for(var f:input)if(Math.abs(f.timestampMs-t)<Math.abs(nearest.timestampMs-t))nearest=f;
                // Uniform targets on an irregular stream could repeat source frames.
                // Fall back to unique monotonic source indices in that case below.
                values=nearest.features.clone();
            }else for(int h=0;h<2;h++) {
                VslTrialEngine.Frame left=null,right=null; int at=h*63,leftIndex=-1,rightIndex=-1;
                for(int sourceIndex=0;sourceIndex<input.size();sourceIndex++) {
                    var f=input.get(sourceIndex);
                    int n=0;for(int k=at;k<at+63;k++)if(f.features[k]!=0)n++;
                    if(n<30)continue;
                    if(f.timestampMs<=t){left=f;leftIndex=sourceIndex;}
                    if(f.timestampMs>=t){right=f;rightIndex=sourceIndex;break;}
                }
                if(left==null||right==null)continue;
                if(left.timestampMs==right.timestampMs)System.arraycopy(left.features,at,values,at,63);
                // Sparse camera cadence is not itself an observed tracking loss.
                // Extend only adjacent, both-tracked observations to 250ms.
                // If an intervening source frame lost this hand, keep 150ms.
                else if(right.timestampMs-left.timestampMs<=(rightIndex==leftIndex+1?250:150)) {
                    float a=(t-left.timestampMs)/(float)(right.timestampMs-left.timestampMs);
                    for(int k=at;k<at+63;k++)values[k]=(1-a)*left.features[k]+a*right.features[k];
                }
            }
            out.add(new VslTrialEngine.Frame(null,t,values,t));
        }
        if(input.size()>=30) {
            // Enforce 30 distinct source timestamps, selecting nearest target
            // within the index bounds needed to reserve all remaining samples.
            out.clear(); int previous=-1;
            for(int j=0;j<30;j++) {
                long t=start+Math.round((end-start)*j/29.0); int hi=input.size()-(30-j),best=previous+1;
                for(int k=best;k<=hi;k++)if(Math.abs(input.get(k).timestampMs-t)<Math.abs(input.get(best).timestampMs-t))best=k;
                out.add(input.get(best)); previous=best;
            }
        }
        return out;
    }
}
