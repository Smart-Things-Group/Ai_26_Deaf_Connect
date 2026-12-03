package vn.deafconnect.pilot;

/** Pure three-class decision contract; UNKNOWN is class index 2 and never a transcript. */
final class VslClassDecision {
    static final int UNKNOWN_INDEX=2;
    private VslClassDecision() { }

    static int choose(float[] probabilities,float rejectionThreshold) {
        if(probabilities==null||probabilities.length!=3)throw new IllegalArgumentException("Expected G01/G02/UNKNOWN probabilities");
        int best=0;
        for(int i=0;i<probabilities.length;i++){
            if(!Float.isFinite(probabilities[i])||probabilities[i]<0f)throw new IllegalArgumentException("Invalid model probability");
            if(probabilities[i]>probabilities[best])best=i;
        }
        float knownScore=Math.max(probabilities[0],probabilities[1]);
        return best!=UNKNOWN_INDEX&&knownScore<rejectionThreshold?UNKNOWN_INDEX:best;
    }
}
