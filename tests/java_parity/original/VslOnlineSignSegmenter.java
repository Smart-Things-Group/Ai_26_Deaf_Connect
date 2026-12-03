package vn.deafconnect.pilot;

import java.util.*;

/** Experimental timestamped motion/rest regions, independent of classifier labels.
 * Loss/staleness/deadlines only reject, never complete a sign. */
final class VslOnlineSignSegmenter {
    static final float MOVING=.014f, QUIET=.007f;
    static final long REST_MS=250, LOSS_MS=750, STALE_MS=500, MAX_MS=8000;
    private final long restMs;private final boolean connectedCycles;
    VslOnlineSignSegmenter(){this(REST_MS,true);}
    VslOnlineSignSegmenter(long restMs,boolean connectedCycles){this.restMs=restMs;this.connectedCycles=connectedCycles;}
    static final class Sample {
        final long at; final float[] values; final boolean visible; final float motion;
        Sample(long at,float[] values,boolean visible,float motion){this.at=at;this.values=values.clone();this.visible=visible;this.motion=motion;}
    }
    static final class Region {
        final String id,evidence; final List<Sample> samples; final long boundaryAt,readyAt;
        Region(List<Sample> samples,long boundary,long ready,String evidence){id=UUID.randomUUID().toString();this.samples=List.copyOf(samples);boundaryAt=boundary;readyAt=ready;this.evidence=evidence;}
    }
    private final ArrayList<Sample> active=new ArrayList<>(),lead=new ArrayList<>();
    private long lastAt=-1,quietAt=-1,quietLast=-1,lossAt=-1; private int onset,quietSamples,renewed; private boolean needsRest;
    String reason="waiting_motion";
    static float motion(float[] previous,float[] current){
        if(previous==null||current==null)return Float.NaN;
        double sum=0;int count=0;
        for(int h=0;h<2;h++){
            int a=h*63,n0=0,n1=0;for(int k=a;k<a+63;k++){if(previous[k]!=0)n0++;if(current[k]!=0)n1++;}
            if(n0<30||n1<30)continue;
            for(int k=a;k<a+63;k++){if(previous[k]==0&&current[k]==0)continue;double d=previous[k]-current[k];sum+=d*d;count++;}
        }
        return count==0?Float.NaN:(float)Math.sqrt(sum/count);
    }
    boolean active(){return !active.isEmpty();}
    Region observe(Sample s){
        if(s.at<=lastAt){reason="duplicate_or_old_sample";return null;}
        lastAt=s.at;
        if(!active()){
            if(needsRest){if(s.visible&&Float.isFinite(s.motion)&&s.motion<=QUIET)needsRest=false;return null;}
            lead.add(s);while(lead.size()>1&&s.at-lead.get(0).at>250)lead.remove(0);
            onset=s.visible&&Float.isFinite(s.motion)&&s.motion>=MOVING?onset+1:0;
            if(onset>=2){active.addAll(lead);lead.clear();quietAt=lossAt=-1;reason="motion_onset";}
            return null;
        }
        active.add(s);
        if(s.at-active.get(0).at>MAX_MS){reject("reject_incomplete_deadline");return null;}
        if(!s.visible){quietAt=quietLast=-1;quietSamples=renewed=0;if(lossAt<0)lossAt=s.at;if(s.at-lossAt>=LOSS_MS)reject("reject_hand_lost_unclear");return null;}
        lossAt=-1;
        if(!Float.isFinite(s.motion)||s.motion>QUIET){
            if(connectedCycles&&Float.isFinite(s.motion)&&s.motion>=MOVING&&quietSamples>=2&&quietLast-quietAt>=120){
                renewed++;
                if(renewed>=2){
                    long boundary=quietAt;ArrayList<Sample> next=new ArrayList<>();for(Sample v:active)if(v.at>=quietLast)next.add(v);
                    Region completed=complete(boundary,s.at,"experimental_online_visible_motion_cycle_v1");
                    clear();active.addAll(next);reason="completed_motion_cycle_next_active";return completed;
                }
                reason="checking_renewed_motion";return null;
            }
            quietAt=quietLast=-1;quietSamples=renewed=0;reason="in_motion";return null;
        }
        if(quietAt<0||renewed>0){quietAt=s.at;quietSamples=0;}
        renewed=0;quietSamples++;quietLast=s.at;
        reason="checking_visible_rest";
        if(s.at-quietAt<restMs||quietSamples<2)return null;
        return complete(quietAt,s.at,"experimental_online_visible_motion_rest_v1");
    }
    private Region complete(long boundary,long ready,String evidence){
        ArrayList<Sample> region=new ArrayList<>();
        // Retain the first 150ms of the final held pose; the remaining quiet
        // interval verifies completion instead of becoming model rest padding.
        for(Sample v:active)if(v.at<=boundary+150)region.add(v);
        long visible=region.stream().filter(v->v.visible).count();
        if(region.size()<2||visible<3||region.get(region.size()-1).at-region.get(0).at<350){reject("reject_short_or_partial");return null;}
        Region output=new Region(region,boundary,ready,evidence);clear();reason="completed_visible_motion_rest";return output;
    }
    void tick(long now){
        if(!active())return;
        if(lastAt>=0&&now-lastAt>STALE_MS)reject("reject_camera_stale");
        else if(lossAt>=0&&now-lossAt>=LOSS_MS)reject("reject_hand_lost_unclear");
    }
    private void reject(String r){clear();needsRest=true;reason=r;}
    void clear(){active.clear();lead.clear();onset=quietSamples=renewed=0;quietAt=quietLast=lossAt=-1;needsRest=false;}
}
