/* pad = fijne candles; tf[k]=index tf-candle van padcandle k; c,lown per tf-candle. */
int k2(int n,const double*o,const double*h,const double*l,const int*tf,const double*c,const double*xn,
 int i,int s,double sl,double tp,int mb,int gap,double*px){
 int b0=tf[i];
 for(int k=i;k<n;k++){
  if(k>i&&tf[k]!=tf[k-1]){int j=tf[k-1]; if(s*(c[j]-xn[j-1])<0||(mb&&tf[k]-b0>=mb)){*px=o[k];return k;}}
  if(gap&&k>i&&s*(o[k]-sl)<=0){*px=o[k];return k;}
  if(s>0?l[k]<=sl:h[k]>=sl){*px=sl;return k;}
  if(s>0?h[k]>=tp:l[k]<=tp){*px=tp;return k;}
 } return -1;}
