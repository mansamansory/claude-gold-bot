#include <math.h>
/* H1 bars; returns exit price, bar. mode0 WEEK mode1 TREND. day[]=handelsdagindex, tr[]=ema20-50 teken geldig op bar, h4end[]=bar sluit H4 */
int sim(int n,const double*o,const double*h,const double*l,const double*c,const int*day,const signed char*tr,const signed char*h4e,
 int i,int s,double R,int mode,double*px){
 double e=o[i],sl=e-s*R,tp=e+s*(mode?5:3)*R,best=e;int maxd=mode?20:5;
 for(int k=i;k<n;k++){
  if(k>i&&(day[k]-day[i]>=maxd||(mode&&tr[k]==-s))){*px=o[k];return k;}
  if(k>i&&s*(o[k]-sl)<=0){*px=o[k];return k;}
  if(s>0?l[k]<=sl:h[k]>=sl){*px=sl;return k;}
  if(s>0?h[k]>=tp:l[k]<=tp){*px=tp;return k;}
  double x=s>0?h[k]:l[k]; if(s*(x-best)>0)best=x;
  if(mode&&h4e[k]&&s*(best-e)>=1.5*R){double t=best-s*1.5*R;if(s*(t-sl)>0)sl=t;}
 }
 return -1;}
