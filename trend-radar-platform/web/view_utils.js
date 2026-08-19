export const palette=['#087f96','#7769b7','#45ad78','#d2865b','#cf58a0','#7a9b37','#d0a031','#4d7fd3','#a46bc8','#d45757'];

export const scoreSignal=s=>(s.strength||0)*(s.novelty||0)*(s.confidence||0)*(s.locality||0);
export const short=(value,n=90)=>String(value??'').length>n?String(value).slice(0,n-1)+'…':String(value??'');
